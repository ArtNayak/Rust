"""Per-parcel risk scores with ensemble uncertainty — M17, T-097 (ADR-0009, ADR-0021).

PACT is trained on bag labels, so it never asserts a per-parcel label: the per-parcel number is
the MIL attention (`ADR-0009`: "instance attention IS the risk map"), scaled by the bag's own
predicted probability of moderate-or-severe rust:

    risk_p = P(bag >= moderate) * attention_p / max_q attention_q      in [0, 1]

It ranks parcels WITHIN a bag; it is not a calibrated per-parcel probability. Uncertainty is
the standard deviation of `risk_p` over the seed ensemble (`ensemble_uncertainty`), computed
from the stored per-seed predictions, so it needs no model weights.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pact.core.exceptions import PactError


def parcel_scores(rows: list[dict], model: str, regime: str) -> pd.DataFrame:
    """Per-(bag, parcel) risk over the seeds of one model and regime.

    Args:
        rows: result rows from `scripts/08_run_experiment.py` run with attention stored (each
            prediction carries `bag_id`, `p_ge`, `parcel_ids`, `attention`).

    Returns:
        One row per `(bag_id, parcel_id)`: `risk` (mean over seeds), `uncertainty` (sd over
        seeds, 0 with one seed), `n_seeds`, `bag_p_ge` (mean bag probability).

    Raises:
        PactError: no rows, or predictions without stored attention (`no_attention`).
    """
    out: list[dict] = []
    for r in rows:
        if r["model"] != model or r["regime"] != regime:
            continue
        for pr in r["predictions"]:
            if "attention" not in pr:
                raise PactError(
                    "parcel_scores: predictions carry no attention (re-run with attention stored).",
                    stage="inference",
                    reason_code="no_attention",
                )
            att = np.asarray(pr["attention"], dtype=float)
            risk = float(pr["p_ge"]) * att / att.max()
            for pid, v in zip(pr["parcel_ids"], risk, strict=True):
                out.append(
                    {
                        "bag_id": pr["bag_id"],
                        "parcel_id": pid,
                        "seed": r["seed"],
                        "risk": float(v),
                        "bag_p_ge": float(pr["p_ge"]),
                    }
                )
    if not out:
        raise PactError(
            f"parcel_scores: no rows for {model}/{regime}.",
            stage="inference",
            reason_code="no_rows",
        )
    df = pd.DataFrame(out)
    g = df.groupby(["bag_id", "parcel_id"])
    return g.agg(
        risk=("risk", "mean"),
        uncertainty=("risk", lambda x: float(np.std(x, ddof=1)) if len(x) > 1 else 0.0),
        n_seeds=("seed", "nunique"),
        bag_p_ge=("bag_p_ge", "mean"),
    ).reset_index()


def ensemble_uncertainty(per_seed: np.ndarray) -> np.ndarray:
    """Standard deviation across the seed axis (axis 0) of `[n_seeds, n_parcels]` scores."""
    if per_seed.ndim != 2:
        raise PactError(
            "ensemble_uncertainty: expected [n_seeds, n_parcels].",
            stage="inference",
            reason_code="bad_shape",
        )
    if per_seed.shape[0] < 2:
        return np.zeros(per_seed.shape[1])
    return per_seed.std(axis=0, ddof=1)
