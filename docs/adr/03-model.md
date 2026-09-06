# Model ADRs

---

## ADR-0008 — No gap-filling: availability masking and continuous-time attention

**Status:** Accepted · **Affects:** M05, M11, M13 · **Implements:** Lever L1

**Context.** The standard approach to irregular satellite time series is to resample onto a fixed grid and interpolate the gaps. This is what the benchmark does. It has a specific cost that matters enormously here.

The Sentinel-1 constellation configuration changed repeatedly across any multi-season study window: a two-satellite six-day repeat until late 2021; a single-satellite twelve-day repeat from December 2021 until Sentinel-1C reached full operations in May 2025; a restored two-satellite configuration after that; a three-satellite transition through mid-2026; and a final C/D pairing with a one-day shift in the six-day pattern. Optical availability varies independently with cloud.

A model that resamples to a fixed grid absorbs all of this as an **unmodelled domain shift** between training seasons and test seasons. Worse, it feeds the network fabricated observations at times when nothing was observed, and the network cannot tell the difference.

**Decision.** PACT ingests observations at their **true acquisition times**. Specifically:

1. One token per (modality, acquisition). **Absent acquisitions are absent tokens** — not rows of nulls, not interpolated values, not zero-filled placeholders.
2. Positional encoding is a **continuous** Fourier function of thermal time τ (F=32 frequencies), defined at arbitrary irregular τ without any grid.
3. Attention carries an additive learned bias `b(τ_i − τ_j)` from a small MLP — a function of the real thermal-time separation between two observations.
4. Padding is masked out of every attention path and every reduction.
5. **No interpolation, compositing, forward-filling, or gap-filling anywhere in the modelling path.** The single narrow exception is seasonal compositing in M05, used *only* for crop masking and parcel segmentation, never as model input — enforced by a test.
6. `is_available` in the feature store is always True: absence is the absence of a row.

**The benchmark deliberately does the opposite.** B6 uses fixed-grid resampling with linear gap-fill. That is not a bug in B6; it is what B6 is (ADR-0019). Ablation A1 turns PACT into the resampling version to measure the difference.

**Alternatives rejected.**
- *Fixed grid + interpolation* — fabricates observations; absorbs the constellation shift as unmodelled noise. This is A1.
- *Fixed grid + missingness indicator* — better, but still fabricates values and still assumes a grid.
- *Recurrent model with time deltas* — workable, but does not give the multi-scale attention structure, and transformers handle long irregular sequences better.

**Consequences.** Variable-length sequences everywhere, so masking must be correct in every reduction — a mean over padded entries is a silent bug, and is specifically tested. The continuous-time bias MLP can explode at large Δτ, so its output is bounded and tested.

**Verification.** Tokenization test asserts token count equals real acquisition count. Masked attention equals attention on truncated input. `ContinuousTimeBias` smooth and bounded over the full Δτ range. Masked reductions equal unmasked reductions on unpadded input. A test asserts composites never enter the modelling path.

---

## ADR-0009 — Multiple-instance learning over survey-unit bags

**Status:** Accepted · **Affects:** M02, M11, M13 · **Implements:** Lever L3

**Context.** ICAR-IIWBR surveillance is scored at village or district granularity. The standard workaround is to hard-assign the survey-unit severity to every pixel or parcel in a neighbourhood. That injects large, systematic label noise — most parcels in a "moderate rust" district are not moderately rusted — and the noise **caps achievable accuracy** regardless of architecture. It also produces a per-parcel map that asserts a per-parcel label the data never contained.

**Decision.** Bag-level supervision matched to the actual label granularity:

- **Bag** = one survey unit × one reporting window. This is what carries the label.
- **Instance** = one parcel's full multi-modal observation sequence within that window.
- **Aggregation** = gated attention pooling (Ilse et al., 2018):
  `a_p = softmax(wᵀ (tanh(V z_p) ⊙ σ(U z_p)))`, `Z_B = Σ a_p z_p`
- **Instance attention `a_p` is the risk map.**

This is how a per-parcel map is produced from village-level labels **without ever asserting a per-parcel label the data does not contain** — a claim the hard-broadcast alternative cannot honestly make.

Two regularizers on the attention: spatial smoothness among adjacent parcels (rust is patchy but spatially autocorrelated) and an entropy penalty (uniform attention would make the map uninformative).

**Alternatives rejected.**
- *Hard label broadcast* — the standard approach, and this is ablation A3.
- *Max pooling over instances* — a degenerate MIL that is unstable with noisy instances.
- *Label smoothing on broadcast labels* — treats a structural problem as a calibration problem.

**Consequences.** Variable-sized bags require ragged collation. Very large bags are capped with a documented sampling rule applied **identically at train and eval**. MIL attention can collapse to uniform, which is a real failure mode — hence the entropy regularizer and a test asserting non-uniformity on a discriminative fixture.

**Verification.** Attention sums to 1 over real instances only, padding excluded. Non-uniform on a discriminative fixture. No parcel in two bags for the same date.

---

## ADR-0011 — Rank-consistent ordinal (CORN) head over binary classification

**Status:** Accepted · **Affects:** M13, M14 · **Implements:** Lever L4

**Context.** ICAR-IIWBR records severity on an ordinal scale (ADR-0010). Collapsing it to binary discards ordering: a binary head treats "trace vs severe" and "moderate vs severe" as equally wrong, when the first is a much bigger error. Under severe label scarcity, discarding information is expensive.

**Decision.** A CORN-style rank-consistent ordinal head producing K−1 = 4 conditional logits:

  P(y > k | y > k−1) = σ(f_k(Z_B)),  k = 1…4

Rank monotonicity is guaranteed by the conditional-probability chain rather than enforced by a penalty. Training uses the full five-level scale. Binary "moderate-or-above" predictions are obtained by thresholding P(y ≥ 3), with the threshold selected **on validation** by maximizing balanced accuracy, and the **threshold-sensitivity curve reported**, not just the chosen operating point.

**Alternatives rejected.**
- *Binary cross-entropy* — discards ordering. This is ablation A4.
- *Multi-class softmax* — treats severity levels as unordered categories.
- *Regression on severity* — implies interval scaling the labels do not have.
- *CORAL* — similar family; CORN relaxes CORAL's shared-weight constraint, which helps at small sample size.

**Consequences.** Levels 1 and 2 will be sparse, so their conditional probabilities will be poorly estimated; per-band recall is reported so this is visible rather than hidden in a pooled number.

**Verification.** Property test: rank monotonicity holds over random inputs, by construction. CORN loss minimized at the correct ordinal target.

---

## ADR-0015 — ViT-small scale (d=192, 8 blocks, ~7.5M params)

**Status:** Accepted · **Affects:** M13

**Context.** The labelled set is in the hundreds of bags. A large model would overfit immediately, and the fairness protocol (ADR-0019) requires the benchmark's parameter count to be matched within ±15% — so the scale decision constrains both models.

**Decision.** `d_model = 192`, depth 8 (2 intra-modal blocks per branch + 6 cross-modal), 6 attention heads grouped into 4 temporal scales, FFN expansion 4×, pre-LayerNorm, dropout 0.1, stochastic depth 0.1, max sequence length 128 tokens per parcel-season. Approximately **7.5M parameters**.

Pre-LN rather than post-LN because it is more stable at the small batch sizes ragged bags force.

**Alternatives rejected.**
- *ViT-base scale (~86M)* — overfits at this label count; also wasteful given ~250 total GPU-hours.
- *Tiny (~2M)* — insufficient capacity for three modalities with cross-modal attention.
- *Post-LN* — less stable at small batch.

**Consequences.** Fits comfortably on a single 16 GB GPU (T4/L4/RTX 4070 class). Pretraining runs in 8–14 hours; one fine-tune in 20–45 minutes; the full ~280-run matrix in 100–200 GPU-hours. The dominant risk in the compute budget is **not** GPU time — it is SAR preprocessing throughput and disk (budget 1–2 TB scratch).

**Verification.** Parameter count asserted within ±15% of B6.

---

## ADR-0016 — Token-level early fusion rather than late fusion of branch embeddings

**Status:** Accepted · **Affects:** M13

**Context.** SAR, optical, and meteorological streams can be fused late (encode each separately, concatenate the pooled embeddings) or early (put all tokens in one sequence and let them attend to each other).

**Decision.** Two-stage: **Stage A**, two intra-modality blocks per branch so each modality forms its own temporal representation; then **Stage B**, six cross-modal blocks over a single concatenated token sequence, with a learned modality-pair attention bias and an availability mask.

**Why early fusion.** The cross-modal interaction this project depends on is **SAR carrying temporal continuity across an optical cloud gap**. That interaction is inherently temporal — it is about a SAR observation at τ=1200 informing the interpretation of optical observations at τ=1150 and τ=1300. Once each branch has been pooled into a single embedding, that temporal relationship is gone. Late fusion structurally cannot express the mechanism being claimed.

**Modality dropout** at p=0.15 during training: with that probability, all tokens of one modality are masked out for a sample. This forces the model not to collapse onto a single modality, gives free robustness when a modality is unavailable at inference, and provides a built-in check on the fusion claim.

**Alternatives rejected.**
- *Late fusion* — cannot express the gap-bridging mechanism. It would also make B7/B8 (optical-only, SAR-only) trivially equivalent to the full model minus a branch, which would weaken the ablation.
- *Pure early fusion, no Stage A* — modalities have very different feature semantics; a little intra-modal processing before mixing helps.
- *Cross-attention only (optical queries SAR)* — asymmetric without justification.

**Consequences.** Longer sequences and higher attention cost than late fusion. Acceptable at max_len 128.

**Verification.** Forward pass correct for ragged bags; modality dropout produces the target rate; B7/B8 configurations run end to end.

---

## ADR-0017 — Structured cross-modal MAE pretraining

**Status:** Accepted · **Affects:** M14 · **Implements:** Lever L6

**Context.** With a few hundred labelled bags, self-supervised pretraining on the abundant unlabelled parcel corpus is the main lever for data efficiency. But **vanilla random-patch masking teaches the wrong invariances here.** Random token masking simulates a kind of missingness that does not occur in satellite data. What actually occurs is: whole dates missing (cloud, revisit gaps) and whole modalities missing.

**Decision.** Pretrain with four composed masking strategies:

| Strategy | Rate | Purpose |
|---|---|---|
| Random token masking | 60% | Standard reconstruction signal |
| **Whole-date block masking** | 25% of dates, contiguous runs of 1–3 | Simulates cloud episodes and sparse-revisit periods |
| **Whole-modality masking** | 15% of samples | Teaches cross-modal inference — what makes SAR usable as an optical-gap bridge |
| Spectral-group masking | 20% of optical tokens | Prevents over-reliance on any single band group |

Three objectives:
1. Masked feature reconstruction, L2 on per-feature standardized values. *(Clarification 2026-09-07: "standardized" means transformed by the fold's `Normalizer` — M12 `splits/normalize.py`, contract C-16, train-fold statistics only. Default method is robust median/IQR, not mean/std; `zscore` is config-selectable. Residual columns and τ are not among the normalized features — see `02-MODULES.md` M12 "Column scope".)*
2. **Cross-modal translation** — predict optical features from SAR alone at co-observed τ, and vice versa. This *directly trains the alignment fusion depends on*, rather than leaving the model to discover it from a scarce labelled set.
3. A light contrastive term between the absolute and peer-residual views of the same parcel.

Corpus: ≥10⁵ parcel-seasons, fold-restricted, **input features only — no label reachable from the pretraining path**. Schedule: AdamW, lr 1.5e-4, 10-epoch warmup, cosine, batch 256, 300 epochs, weight decay 0.05.

**Gate G6.** Linear probe on a held-out validation fold must beat the from-scratch fine-tuned model by a non-trivial margin. **If it does not, L6 is dropped and the negative result is reported.** L1–L5 do not depend on pretraining.

**Alternatives rejected.**
- *Vanilla random-patch MAE* — this is ablation A6.
- *No pretraining* — ablation A7.
- *Contrastive-only (SimCLR-style)* — weaker for dense temporal reconstruction.
- *Pretrained remote-sensing foundation model* — none currently handles irregular multi-modal parcel time series on a thermal-time axis, which is the whole point.

**Consequences.** Pretraining adds 8–14 GPU-hours and a gate that can fail. A failure is a genuine finding worth a paragraph, not a setback to hide.

**Verification.** Each masking strategy hits its target rate within tolerance; date-block masking produces contiguous runs; each loss decreases on a fixture; cross-modal translation correlates with truth on held-out data; no label column reachable from the pretraining path.
