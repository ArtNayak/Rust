# 09 — Glossary

Read this instead of guessing. Several of these terms mean something specific in this project that differs from their general usage.

---

## Project-specific terms

**Parcel** — A contiguous wheat field polygon derived from segmenting the wheat mask, minimum 0.2 ha. The analysis unit. Not a pixel, not a grid cell, not a farm.

**Instance** — One parcel's full multi-modal observation sequence over the analysis window. What MIL aggregates over.

**Bag** — The set of instances within one ICAR-IIWBR survey unit for one reporting window. **The bag carries the label, not the instance.** This is the central structural decision of the project (ADR-0009).

**τ (tau) / thermal time** — Accumulated growing-degree-days since estimated sowing. The temporal coordinate. τ, not calendar date, indexes every observation in the model (ADR-0007).

**Anchoring** — Estimating a parcel's sowing date so its thermal-time axis can be computed. "Fallback-anchored" means the estimate came from SAR phenology or the district modal sowing date rather than an optical curve fit — such parcels are reported separately, never pooled silently.

**Peer reference** — The robust value of a feature across a parcel's k=30 matched neighbours at the same τ. Residuals against it cancel atmosphere, calibration, weather, and phenology at once. Uses the **healthy quantile** (75th percentile by NDVI), not the median, to resist contamination during regional epidemics (ADR-0013).

**Self reference** — Deviation of a parcel's later observations from its own extrapolated early-season trajectory.

**Lever (L1–L6)** — One of the six architectural hypotheses the accuracy gain is supposed to come from. A lever is a **hypothesis with a matched ablation**, not a feature. A lever showing no gain is a reportable negative result.

**Shortcut baseline (SC1–SC4)** — A model given only weather, only geography, only date, or only acquisition metadata. If one of these approaches PACT's accuracy, PACT is not using the crop signal (ADR-0027).

**B6** — The RustMAE-class re-implementation. **The only valid comparator.** Deliberately built with fixed-grid resampling, calendar encoding, hard label broadcast, and a binary head. These are not bugs.

**B9** — PACT, full configuration. The proposed model.

**Fold-agnostic / fold-dependent** — Whether a computation may use all data or only train-fold data. The hard boundary sits at the feature store. Anything *fitted* — masks, curve calibrations, neighbourhoods, normalization statistics, thresholds, pseudo-labels — is fold-dependent (`01-ARCHITECTURE.md` §2).

**Constellation regime** — Which Sentinel-1 satellites were operating at a given date, and hence the effective revisit. `2sat_6day`, `1sat_12day`, `3sat_transition`, `cd_6day`. Derived from acquisition time, never hand-set.

**Quarantine** — Where a failed record goes, with a reason code, while the pipeline continues. Distinct from dropping, which is forbidden (ADR-0028).

**MDE (minimum detectable effect)** — The smallest accuracy difference the current sample size can detect at α=0.05. A required field of every statistical test result. A non-significant result below the MDE is "underpowered", never "no difference".

---

## Remote sensing

**SAR** — Synthetic Aperture Radar. Active microwave sensing. Measures physical structure and dielectric (moisture) properties. **Does not measure pigment or reflectance** — this is why the project does not claim pre-symptomatic detection.

**Sentinel-1** — ESA C-band SAR constellation. IW mode, VV+VH dual polarization, ~10 m posting. Cloud-independent.

**Sentinel-2** — ESA optical constellation, 13 bands at 10–60 m, ~5-day nominal revisit. L2A = atmospherically corrected surface reflectance.

**GRD** — Ground Range Detected. The Sentinel-1 product level used here (amplitude, no phase).

**IW** — Interferometric Wide swath. Sentinel-1's default land acquisition mode.

**VV / VH** — Vertical transmit–vertical receive / vertical transmit–horizontal receive polarization. VH is more sensitive to volume scattering from canopy structure.

**σ⁰ / β⁰ / γ⁰** — Backscatter coefficient conventions. β⁰ is radar-brightness; σ⁰ references ground area; **γ⁰ references the plane perpendicular to the look direction and is less terrain-sensitive**. This project uses γ⁰ (ADR-0004).

**Terrain flattening** — Correcting backscatter for local terrain slope using a DEM. Necessary for the hills generalization set.

**Layover / shadow** — SAR geometric distortions in steep terrain. Masked and excluded, never silently included.

**Incidence angle** — Angle between the radar beam and the surface normal. Backscatter varies systematically with it, so it is normalized to a reference angle and retained as a covariate — otherwise it becomes a shortcut feature (SC4).

**Relative orbit** — Which repeat ground track a scene came from. Determines viewing geometry. **A stratification key** — if positives and negatives come from different orbits, the model learns orbit rather than disease (ADR-0012).

**Ascending / descending** — Orbit direction, roughly evening vs. morning overpass. Never mixed without recording it.

**Speckle** — Multiplicative interference noise inherent to coherent radar. Suppressed here by **parcel-level aggregation, not a spatial filter** — a filter would destroy the within-parcel heterogeneity that is a disease feature (ADR-0004).

**SCL** — Scene Classification Layer, Sentinel-2 L2A's per-pixel cloud/shadow/snow classification.

**NDVI / EVI2** — Vegetation greenness indices.

**Red edge** — The 700–740 nm transition where vegetation reflectance rises sharply. Sensitive to chlorophyll content, and the band region where rust's pigment degradation is most visible. Sentinel-2 bands B5, B6, B7.

**NDRE** — Normalized Difference Red Edge index.

**REDSI** — Red-Edge Disease Stress Index. A published index for wheat yellow rust severity; used both as baseline B2 and as a feature inside PACT.

**PSRI / ARI / CIre / NDWI / NDMI** — Senescence, anthocyanin, chlorophyll, water, and moisture indices respectively.

**Zonal statistics** — Summarizing raster values within a polygon. Here: mean, median, std, p10, p90 per parcel per acquisition. **std and p90−p10 are features, not diagnostics.**

**STAC** — SpatioTemporal Asset Catalog. The API standard used to query CDSE.

**CDSE** — Copernicus Data Space Ecosystem. The primary data source (ADR-0003).

---

## Agronomy and pathology

**Rabi** — The winter cropping season in India, roughly November sowing to April harvest. Wheat is the principal Rabi crop.

**Wheat rust** — Fungal disease caused by *Puccinia* species. **Yellow/stripe rust** (*P. striiformis*), **brown/leaf rust** (*P. triticina*), **black/stem rust** (*P. graminis*). Yellow rust dominates the North Indian plains and hills; brown rust is more widespread.

**Latent period** — Time between infection and visible symptoms. Hyperspectral sensors can detect pigment change during it; **C-band SAR and broadband multispectral cannot**, which is why this project claims detection, not early warning.

**Modified Cobb scale** — Standard rust severity scoring: percentage of leaf area affected, often paired with a host-response letter (R resistant, MR moderately resistant, MS moderately susceptible, S susceptible).

**GDD** — Growing Degree Days. Accumulated heat units. Here: `max(0, min(T_mean, 30 °C) − 0 °C)` summed daily since sowing.

**Phenophase** — A crop growth stage. Estimated here from the NDVI curve: green-up (emergence), peak greenness (heading), senescence onset.

**Tillering / first node / heading / grain fill** — Successive wheat growth stages. The analysis window runs roughly first node to late grain fill, defined in τ.

**Terminal heat stress** — Late-season high temperature causing premature senescence. **Produces optical and structural signatures overlapping with rust** — one of the confounds behind the stress-specificity problem (ADR-0027).

**Lodging** — Crop flattening from wind, rain, or hail. Another rust-mimicking confound, and one that is highly visible to SAR.

**ICAR-IIWBR** — Indian Council of Agricultural Research – Indian Institute of Wheat and Barley Research. Publishes the Wheat Crop Health Newsletter. **The primary ground truth.**

**RustTracker.org** — CIMMYT-coordinated global cereal rust monitoring system. Secondary ground truth.

**KVK** — Krishi Vigyan Kendra. District-level agricultural extension centres. A source of non-rust stress labels.

---

## Machine learning

**MIL** — Multiple Instance Learning. Labels attach to bags of instances rather than to instances. The principled response to village-level labels (ADR-0009).

**Gated attention pooling** — The MIL aggregation used here (Ilse et al., 2018). Instance attention weights are the risk map.

**MAE** — Masked Autoencoder. Self-supervised pretraining by reconstructing masked inputs.

**CORN** — Conditional Ordinal Regression for Neural networks. Rank-consistent ordinal head producing K−1 conditional logits. Monotonicity holds by construction, not by penalty (ADR-0011).

**Balanced accuracy** — Mean of per-class recall. **The primary metric.** Robust to class imbalance in a way bare accuracy is not.

**PR-AUC** — Area under the precision-recall curve. Preferred over ROC-AUC under strong imbalance.

**MCC** — Matthews Correlation Coefficient. A balanced single-number summary of the confusion matrix.

**ECE** — Expected Calibration Error. How well predicted probabilities match observed frequencies.

**Mean teacher** — Semi-supervised method where a student is regularized toward an EMA teacher on unlabelled data.

**EMA** — Exponential Moving Average of model weights. Used for evaluation, consistently across all models.

**Layer-wise LR decay** — Lower learning rates for earlier layers when fine-tuning a pretrained encoder.

**GroupKFold** — Cross-validation where a grouping key never splits across folds. Used for spatial blocking.

**Leakage** — Information from the test fold influencing training. Here it hides in *fitted preprocessing*: masks, curve calibrations, neighbourhoods, normalization statistics. **The project's most likely silent failure mode** (ADR-0018).

**McNemar's test** — Paired significance test for two classifiers on identical test items. Far more powerful than an unpaired test here.

**Holm–Bonferroni** — Multiple-comparison correction applied across the pre-declared ablation family.
