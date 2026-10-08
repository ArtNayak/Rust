"""The assembled PACT model — M13, T-082 (ADR-0009 / ADR-0011 / ADR-0016 / ADR-0017).

Fine-tuning path (`forward`): per-instance token sequences -> `PACTEncoder` ->
masked-mean pooling -> instance embeddings -> `GatedAttentionMIL` -> severity
head, plus optional auxiliary heads. The MIL attention over real instances IS
the per-parcel risk map.

Pretraining path (`pretrain_forward`, the contract `training.pretrain.pretrain`
drives): reconstruction on the absolute view, cross-modal translation from the
other modality only, and absolute-vs-residual embeddings for the contrastive
term. See `02-MODULES.md` M13 "Pretraining model contract".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch
from torch import nn

from pact.core.exceptions import PactError
from pact.core.types import Modality
from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
from pact.models.pact.attention import windows_from_groups
from pact.models.pact.encoder import PACTEncoder
from pact.models.pact.heads import (
    BinaryHead,
    CORNHead,
    ForecastHead,
    InstanceHead,
    ReconstructionHead,
    build_head,
)
from pact.models.pact.mil import GatedAttentionMIL

if TYPE_CHECKING:
    from omegaconf import DictConfig

    from pact.datasets.collate import BagBatch

_D_MAX = 28
_SAR, _OPT, _MET = (list(Modality).index(m) for m in (Modality.SAR, Modality.OPT, Modality.MET))


def _residual_columns() -> torch.Tensor:
    """`[3, d_max]` bool: True where a modality's slot holds a peer/self residual feature."""
    out = torch.zeros(len(Modality), _D_MAX, dtype=torch.bool)
    for code, cols in ((_SAR, SAR_FEATURES), (_OPT, OPT_FEATURES), (_MET, MET_FEATURES)):
        for j, name in enumerate(cols):
            out[code, j] = name.startswith(("peer_resid_", "self_resid_"))
    return out


def _column_mask(names: list[str]) -> torch.Tensor:
    """`[3, d_max]` bool: True at the slots of the named feature columns (ablation A5 / A9)."""
    out = torch.zeros(len(Modality), _D_MAX, dtype=torch.bool)
    lookup = {_SAR: SAR_FEATURES, _OPT: OPT_FEATURES, _MET: MET_FEATURES}
    for name in names:
        hit = False
        for code, cols in lookup.items():
            if name in cols:
                out[code, cols.index(name)] = True
                hit = True
        if not hit:
            raise PactError(
                f"PACT: drop_columns names an unknown feature column {name!r}.",
                stage="models",
                reason_code="unknown_drop_column",
            )
    return out


@dataclass
class PretrainOutput:
    """What a pretraining model returns for one padded batch of B sequences (T tokens, d_max).

    recon: `[B,T,d]` predicted standardized features of every token.
    translation: `[B,T,d]` each token's features predicted from the OTHER modality's tokens
        only (the model must enforce this; `PACT` does so with source-only passes).
    z_abs, z_res: `[B,D]` parcel embeddings of the absolute and peer-residual views.
    """

    recon: torch.Tensor
    translation: torch.Tensor
    z_abs: torch.Tensor
    z_res: torch.Tensor


@dataclass
class PACTOutput:
    """`bag_logits [B,K-1]` (CORN) or `[B,1]` (binary); aux outputs are None when disabled."""

    bag_logits: torch.Tensor
    instance_attention: torch.Tensor  # [B,I], sums to 1 over real instances, 0 on padding
    instance_logits: torch.Tensor | None
    forecast_logits: torch.Tensor | None
    embeddings: dict[str, torch.Tensor]  # "bag" [B,d], "instance" [B,I,d]


class PACT(nn.Module):
    """PACT: encoder + MIL + severity head + optional auxiliary heads (see module docstring)."""

    def __init__(self, cfg: DictConfig) -> None:
        super().__init__()
        d = int(cfg.d_model)
        self.d_model = d
        windows = windows_from_groups(list(cfg.attn_scale_groups))
        self.encoder = PACTEncoder(
            d_model=d,
            windows_gdd=windows,
            bias_hidden=int(cfg.bias_hidden),
            bias_tau_scale_gdd=float(cfg.bias_tau_scale_gdd),
            bias_max=float(cfg.bias_max),
            ffn_mult=int(cfg.ffn_mult),
            dropout=float(cfg.dropout),
            drop_path=float(cfg.drop_path),
            n_intra=int(cfg.n_intra),
            n_cross=int(cfg.n_cross),
            modality_dropout=float(cfg.modality_dropout),
            tau_n_freq=int(cfg.tau_n_freq),
            tau_period_max_gdd=float(cfg.tau_period_max_gdd),
            tau_period_min_gdd=float(cfg.tau_period_min_gdd),
            n_quality=int(cfg.n_quality),
        )
        self.mil = GatedAttentionMIL(d, int(cfg.mil_attn_dim), float(cfg.dropout))
        self.head: CORNHead | BinaryHead = build_head(str(cfg.head), d, int(cfg.n_severity_levels))
        self.instance_head = InstanceHead(d) if bool(cfg.instance_head) else None
        self.forecast_head = ForecastHead(d) if bool(cfg.forecast_head) else None
        # pretraining-only parts
        self.recon_head = ReconstructionHead(d, _D_MAX) if bool(cfg.recon_head) else None
        self.translation_head = ReconstructionHead(d, _D_MAX) if bool(cfg.recon_head) else None
        self.hidden_proj = nn.Linear(
            _D_MAX, d, bias=False
        )  # tells the encoder which cells are hidden
        self.contrast_proj = nn.Linear(d, d)
        self.residual_cols: torch.Tensor
        self.register_buffer("residual_cols", _residual_columns())
        # Ablation flags (configs/ablation/*.yaml): columns removed from the input (A5, A9) and the
        # bag pooling (A3: 'mean' replaces gated attention: hard label broadcast + mean pooling).
        self.drop_cols: torch.Tensor
        self.register_buffer("drop_cols", _column_mask(list(cfg.get("drop_columns", []))))
        self.pooling = str(cfg.get("pooling", "attention"))
        if self.pooling not in ("attention", "mean"):
            raise PactError(
                f"PACT: pooling={self.pooling!r} not in ('attention', 'mean').",
                stage="models",
                reason_code="unknown_pooling",
            )

    # -- shared -----------------------------------------------------------------

    @staticmethod
    def _pool(h: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        """Masked mean over tokens: `h [N,T,d]`, `mask [N,T]` -> `[N,d]` (0 if no real token)."""
        w = mask.unsqueeze(-1).to(h.dtype)
        return (h * w).sum(1) / w.sum(1).clamp_min(1.0)

    def _flag_missing(
        self, features: torch.Tensor, modality: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """NaN cells -> 0 plus an explicit 'missing' flag (never silent); ablated columns -> 0.

        C-05 allows NaN in documented columns (`dpsvi`, peer/self residuals). The model is told
        which cells are missing through the same learned embedding as hidden cells. Columns named
        in `drop_columns` (ablations A5 / A9) are removed outright: zeroed and never flagged, so
        the model cannot tell they ever existed.
        """
        missing = features.isnan()
        feats = features.nan_to_num(0.0)
        drop = self.drop_cols[modality]
        return feats * ~drop, missing & ~drop

    # -- fine-tuning ------------------------------------------------------------

    def forward(self, batch: BagBatch) -> PACTOutput:
        b, i, t, _ = batch.features.shape
        flat = lambda x: x.reshape(b * i, *x.shape[2:])  # noqa: E731
        feats, missing = self._flag_missing(flat(batch.features), flat(batch.modality))
        h, mask = self.encoder(
            feats,
            flat(batch.modality),
            flat(batch.tau),
            flat(batch.quality),
            flat(batch.token_mask),
            extra=self.hidden_proj(missing.float()),
        )
        z = self._pool(h, mask).reshape(b, i, self.d_model)
        if self.pooling == "mean":  # ablation A3: no attention, every real instance weighs the same
            w = batch.instance_mask.to(z.dtype)
            attn = w / w.sum(dim=1, keepdim=True)
            bag = (attn.unsqueeze(-1) * z).sum(dim=1)
        else:
            bag, attn = self.mil(z, batch.instance_mask)
        return PACTOutput(
            bag_logits=self.head(bag),
            instance_attention=attn,
            instance_logits=None if self.instance_head is None else self.instance_head(z),
            forecast_logits=None if self.forecast_head is None else self.forecast_head(bag),
            embeddings={"bag": bag, "instance": z},
        )

    # -- pretraining ------------------------------------------------------------

    def pretrain_forward(
        self,
        features: torch.Tensor,
        modality: torch.Tensor,
        tau: torch.Tensor,
        quality: torch.Tensor,
        token_mask: torch.Tensor,
        hidden: torch.Tensor,
    ) -> PretrainOutput:
        """The ADR-0017 pretraining contract (see `02-MODULES.md` M13)."""
        if self.recon_head is None or self.translation_head is None:
            raise RuntimeError("pretrain_forward needs cfg.recon_head = true")
        features, missing = self._flag_missing(features, modality)
        hidden = hidden | missing  # a missing cell is flagged exactly like a hidden one
        resid = self.residual_cols[modality]  # [N,T,28]

        # 1. reconstruction on the ABSOLUTE view: residual columns zeroed, hidden cells zeroed.
        x_abs = features * ~hidden * ~resid
        h, mask = self.encoder(
            x_abs, modality, tau, quality, token_mask, extra=self.hidden_proj(hidden.float())
        )
        recon = self.recon_head(h)
        z_abs = self.contrast_proj(self._pool(h, mask))

        # 2. translation: one batched pass per direction in which ONLY the source modality's
        #    features are visible and ONLY source tokens are attended as keys.
        passes = []
        for src in (_SAR, _OPT):
            visible = (modality == src).unsqueeze(-1)  # [N,T,1]
            passes.append(
                (
                    features * visible * ~hidden * ~resid,
                    token_mask & (modality == src),
                    (~visible | hidden),
                )
            )
        x_t = torch.cat([p[0] for p in passes])
        m_t = torch.cat([p[1] for p in passes])
        hid_t = torch.cat([p[2] for p in passes])
        n = features.shape[0]
        h_t, _ = self.encoder(
            x_t,
            modality.repeat(2, 1),
            tau.repeat(2, 1),
            quality.repeat(2, 1),
            m_t,
            extra=self.hidden_proj(hid_t.float()),
            modality_dropout_on=False,
        )
        pred_t = self.translation_head(h_t)  # [2N,T,28]
        from_sar, from_opt = pred_t[:n], pred_t[n:]  # (SAR visible -> predicts OPT) / (OPT -> SAR)
        translation = torch.where(
            (modality == _OPT).unsqueeze(-1),
            from_sar,
            torch.where((modality == _SAR).unsqueeze(-1), from_opt, torch.zeros_like(from_sar)),
        )

        # 3. residual-only view for the contrastive term.
        x_res = features * resid
        h_r, mask_r = self.encoder(
            x_res, modality, tau, quality, token_mask, modality_dropout_on=False
        )
        z_res = self.contrast_proj(self._pool(h_r, mask_r))
        return PretrainOutput(recon, translation, z_abs, z_res)
