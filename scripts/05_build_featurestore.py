"""M06 + M08–M10 feature-store runner (thin CLI — 01-ARCHITECTURE.md §6).

**PROVISIONAL — Gate G3 pilot only** (T-113, ADR-0003 amendment). Builds the
C-05 `ParcelObservation` store for the Ambala/Sirsa × Rabi 2023-24 / 2024-25
subset so Gate G3 can be re-evaluated on real numbers. Every artifact is
provisional and is superseded by the full fold-based CDSE/SNAP + P4-split
rerun (T-053/T-054).

Optical + SAR come from GEE (`acquisition.gee`, one row per real acquisition —
no compositing). Meteo comes from the existing CDS ERA5-Land path
(`meteo.ingest`, unchanged). Anchoring, thermal time and references are the
existing M09/M10 functions; references run against a **provisional single
train mask** (all pilot parcels = train) because real P4 folds do not exist
yet — recorded, not hidden.

Stages (run one at a time or `--stage all`):
  optical     GEE S2 → data/interim/gee/<region>_opt_<district>_<season>.parquet
  sar         GEE S1 → data/interim/gee/<region>_sar_<district>_<season>.parquet
  meteo       CDS ERA5-Land → data/processed/meteo_daily/<district>_<season>.nc
  anchor      per-parcel fallback ladder → C-06 anchoring cols + fallback-rate report
  thermaltime tau_gdd on the opt/sar rows, and on met via the district-modal
              sowing anchor (OBS-039 fix — met was previously never anchored)
  references  provisional peer/self residuals (single train mask)
  write       assemble C-05 rows (all 3 modalities) → write_parcel_obs
  validate    assert_valid on every partition

Usage:
    uv run python scripts/05_build_featurestore.py --region pilot_ph --stage optical
"""

from __future__ import annotations

import argparse
import logging
import unicodedata
from datetime import date

import geopandas as gpd
import pandas as pd

from pact.acquisition.gee import fetch_optical_obs, fetch_sar_obs
from pact.core.config import load_config
from pact.core.logging import get_logger
from pact.core.paths import get_paths

_LOGGER = get_logger(__name__)
_STAGES = ("optical", "sar", "meteo", "anchor", "thermaltime", "references", "write", "validate")


# ponytail: _district_polygons / _season_window duplicated from
# scripts/03_preprocess.py (now ~30/6 lines). Lift to a shared module only if
# a third script needs them — a cross-script import is worse than this.
def _normalize_name(name: str) -> str:
    """Strip diacritics for state-name matching (geoBoundaries spells some
    with them, e.g. "Himāchal Pradesh"; region configs don't)."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")


def _district_polygons(cfg) -> gpd.GeoDataFrame:
    """The region config's districts, as EPSG:4326 polygons from geoBoundaries.

    India has more than one district sharing a bare name across states
    (found live, 2026-09-13, `03_preprocess.py`: "Bilaspur" exists in both
    Himachal Pradesh and Chhattisgarh; `district.geojson`'s `shapeName`
    carries no state). A name matching more than one polygon is
    disambiguated via `cfg.region.district_states[name]` -- the polygon
    whose representative point falls inside that state's boundary
    (`state.geojson`) is kept. **Raises** if a name is ambiguous with no
    configured state (never silently picks one) or if the configured state
    doesn't resolve to a boundary. Kept in lockstep with
    `03_preprocess.py`'s copy — same bug, same fix, both duplicated on
    purpose (see the `ponytail:` note above).
    """
    path = get_paths(cfg).raw / "groundtruth" / "boundaries" / "district.geojson"
    gdf = gpd.read_file(path).to_crs("EPSG:4326")
    wanted = list(cfg.region.districts)
    hit = gdf[gdf["shapeName"].isin(wanted)][["shapeName", "geometry"]]
    missing = sorted(set(wanted) - set(hit["shapeName"]))
    if missing:
        raise SystemExit(f"district.geojson has no polygon for {missing}")

    dupes = sorted(hit["shapeName"][hit["shapeName"].duplicated(keep=False)].unique())
    if dupes:
        district_states = dict(cfg.region.get("district_states", {}) or {})
        unconfigured = [d for d in dupes if d not in district_states]
        if unconfigured:
            raise SystemExit(
                f"district.geojson has >1 polygon for {unconfigured} -- add each to "
                f"{cfg.region.name}.yaml's district_states to disambiguate by state"
            )
        states_path = get_paths(cfg).raw / "groundtruth" / "boundaries" / "state.geojson"
        states = gpd.read_file(states_path).to_crs("EPSG:4326")
        states["_norm"] = states["shapeName"].apply(_normalize_name)
        keep_idx = []
        for name in dupes:
            wanted_state = _normalize_name(district_states[name])
            state_poly = states[states["_norm"] == wanted_state]
            if state_poly.empty:
                raise SystemExit(f"state.geojson has no polygon for {district_states[name]!r}")
            state_geom = state_poly.geometry.iloc[0]
            candidates = hit[hit["shapeName"] == name]
            in_state = candidates[candidates.geometry.representative_point().within(state_geom)]
            if len(in_state) != 1:
                raise SystemExit(
                    f"{name!r}: expected exactly 1 polygon inside {district_states[name]!r}, "
                    f"found {len(in_state)}"
                )
            keep_idx.append(in_state.index[0])
        hit = pd.concat([hit[~hit["shapeName"].isin(dupes)], hit.loc[keep_idx]])

    return hit.rename(columns={"shapeName": "district"}).reset_index(drop=True)


def _season_window(cfg, season: int) -> tuple[date, date]:
    """Rabi `season` acquisition window from the region config's explicit month-days."""
    sm, sd = (int(x) for x in str(cfg.region.season_window.start_month_day).split("-"))
    em, ed = (int(x) for x in str(cfg.region.season_window.end_month_day).split("-"))
    return date(season, sm, sd), date(season + 1, em, ed)


def _parcels(cfg) -> gpd.GeoDataFrame:
    """`04_build_parcels`'s output for this region (C-06-subset), EPSG:4326.

    Sampled to `cfg.region.parcel_sample_n` per district-season when set — the
    GEE export path can't carry the full parcel set (no EE asset without a
    GCS bucket). Deterministic (`parcel_sample_seed`).

    The parcels `BagDataset` will actually tokenise — each bag's `parcel_ids`
    run through the same instance cap (`_cap_seed` / `max_instances_per_bag`) —
    are force-included regardless of the sample. A random sample has no reason
    to contain a bag's specific member parcels, and `BagDataset` raises on a
    bag parcel with no obs. The sample then tops up each district-season to
    `parcel_sample_n` for the reference stage's peer pool.

    When a bags file exists the parcel set is also restricted to the
    `(district, season)` cells that actually carry a bag — a GEE per-parcel
    export for a cell with no bag is pure quota/time waste (the feature store
    only feeds `BagDataset`). Drop the bags file to fetch every cell.
    """
    path = get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_parcels.parquet"
    g = gpd.read_parquet(path)
    if g.crs is not None and g.crs.to_epsg() != 4326:
        g = g.to_crs(4326)
    n = cfg.region.get("parcel_sample_n")
    if not n:
        return g

    import hashlib

    import numpy as np
    import pandas as pd

    # ponytail: mirrors pact.datasets.bagset._cap_seed / _cap_parcels verbatim.
    # Not imported from there — bagset pulls in torch, which the feature-store
    # builder has no business loading. If the cap rule changes, change both.
    def _cap_seed(bag_id: str, s: int) -> int:
        return int.from_bytes(hashlib.sha256(f"{bag_id}:{s}".encode()).digest()[:8], "big")

    seed = int(cfg.region.get("parcel_sample_seed", 42))
    cap = int(cfg.datasets.max_instances_per_bag)
    cap_seed = int(cfg.seed)
    bags_path = get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_bags.parquet"
    must_keep: set[str] = set()
    if bags_path.exists():
        bags = pd.read_parquet(bags_path, columns=["bag_id", "district", "season", "parcel_ids"])
        cells = set(zip(bags["district"], bags["season"].astype(int), strict=True))
        before = len(g)
        g = g[[(d, int(s)) in cells for d, s in zip(g["district"], g["season"], strict=True)]]
        _LOGGER.info(
            "_parcels: restricted to %d bag-bearing cell(s) — %d/%d parcels",
            len(cells),
            len(g),
            before,
        )
        for row in bags.itertuples():
            ids = [str(p) for p in row.parcel_ids]
            if len(ids) > cap:
                rng = np.random.default_rng(_cap_seed(row.bag_id, cap_seed))
                ids = list(rng.choice(sorted(ids), size=cap, replace=False))
            must_keep.update(ids)

    def _take(s: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        keep = s[s["parcel_id"].isin(must_keep)]
        rest = s[~s["parcel_id"].isin(must_keep)]
        room = max(0, int(n) - len(keep))
        topup = rest.sample(min(len(rest), room), random_state=seed)
        return pd.concat([keep, topup])

    g = (
        g.groupby(["district", "season"], group_keys=False)[g.columns.tolist()]
        .apply(_take)
        .reset_index(drop=True)
    )
    return g


def _gee_dir(cfg):
    d = get_paths(cfg).interim / "gee"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _fetch_stage(cfg, modality: str) -> None:
    """`optical` / `sar` — GEE fetch per district-season, one parquet each."""
    fetch = fetch_optical_obs if modality == "optical" else fetch_sar_obs
    tag = "opt" if modality == "optical" else "sar"
    parcels = _parcels(cfg)
    for _, drow in _district_polygons(cfg).iterrows():
        district = drow["district"]
        for season in (int(s) for s in cfg.region.seasons):
            out = _gee_dir(cfg) / f"{cfg.region.name}_{tag}_{district}_{season}.parquet"
            if out.exists():
                _LOGGER.info("%s: %s exists, skipping", modality, out.name)
                continue
            sub = parcels[(parcels["district"] == district) & (parcels["season"] == season)]
            if sub.empty:
                _LOGGER.warning("%s: no parcels for %s/%s", modality, district, season)
                continue
            start, end = _season_window(cfg, season)
            _LOGGER.info(
                "%s: %s/%s — %d parcels, %s..%s", modality, district, season, len(sub), start, end
            )
            df = fetch(sub, start, end, cfg, f"pact_{cfg.region.name}_{tag}_{district}_{season}")
            df.insert(0, "district", district)
            df.insert(1, "season", season)
            df.to_parquet(out, index=False)
            _LOGGER.info(
                "%s: wrote %d rows (%d parcels, %d dates) → %s",
                modality,
                len(df),
                df["parcel_id"].nunique() if len(df) else 0,
                df["acquisition_time"].dt.date.nunique() if len(df) else 0,
                out.name,
            )


def _meteo_stage(cfg) -> None:
    """CDS ERA5-Land → daily district-scale meteo (C-05 met columns + gdd_daily).

    One `fetch_era5` per season over the combined district bbox (ERA5-Land is
    ~9 km — a district is a handful of grid cells), then spatial-mean per
    district. `conducive_hours_cum` is a plain cumsum from the window start.
    ponytail: cumsum from window start, not per-parcel sowing — a P4 concern
    once real folds/anchors exist.
    """
    import xarray as xr

    from pact.meteo.conducive import conducive_hours
    from pact.meteo.gdd import daily_gdd
    from pact.meteo.ingest import dewpoint_to_rh, fetch_era5, to_daily

    dpolys = _district_polygons(cfg)
    combined = dpolys.geometry.unary_union
    out_dir = get_paths(cfg).processed / "meteo_daily"
    out_dir.mkdir(parents=True, exist_ok=True)

    for season in (int(s) for s in cfg.region.seasons):
        targets = {d: out_dir / f"{d}_{season}.nc" for d in dpolys["district"]}
        if all(p.exists() for p in targets.values()):
            _LOGGER.info("meteo: season %s all districts done, skipping", season)
            continue
        start, end = _season_window(cfg, season)
        _LOGGER.info("meteo: fetching ERA5-Land %s..%s (combined bbox)", start, end)
        nc = fetch_era5(combined, start, end, cfg)
        with xr.open_dataset(nc) as hourly:
            for drow in dpolys.itertuples():
                out = targets[drow.district]
                if out.exists():
                    continue
                minx, miny, maxx, maxy = drow.geometry.bounds
                sub = hourly.sel(latitude=slice(maxy, miny), longitude=slice(minx, maxx)).mean(
                    dim=[d for d in ("latitude", "longitude") if d in hourly.dims]
                )
                daily = to_daily(sub)
                daily["gdd_daily"] = daily_gdd(daily["t_mean_c"])
                t_c = sub["t2m"] - 273.15
                rh = dewpoint_to_rh(t_c, sub["d2m"] - 273.15)
                ch = conducive_hours(t_c, rh)
                daily["conducive_hours"] = ch
                daily["conducive_hours_cum"] = ch.cumsum(dim="time")
                daily.to_netcdf(out)
                _LOGGER.info(
                    "meteo: %s/%s — %d days, gdd_daily %.1f..%.1f → %s",
                    drow.district,
                    season,
                    daily.sizes["time"],
                    float(daily["gdd_daily"].min()),
                    float(daily["gdd_daily"].max()),
                    out.name,
                )


_STATE = {"Ambala": "Haryana", "Sirsa": "Haryana"}


def _state_of(cfg, district: str) -> str:
    """District → state. `cfg.region.state` (single-state slices) wins; else the
    pilot's hardcoded map; else the geocoded bags frame."""
    st = cfg.region.get("state")
    if st:
        return str(st)
    if district in _STATE:
        return _STATE[district]
    import pandas as pd

    b = pd.read_parquet(
        get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_bags.parquet",
        columns=["district", "state"],
    )
    return str(b.loc[b["district"] == district, "state"].iloc[0])


_PASS_CODE = {"asc": 0.0, "desc": 1.0}
_S2_BANDS_L = ["b02", "b03", "b04", "b05", "b06", "b07", "b08", "b8a", "b11", "b12"]


def _opt_parquet(cfg, district: str, season: int):
    return _gee_dir(cfg) / f"{cfg.region.name}_opt_{district}_{season}.parquet"


def _sar_parquet(cfg, district: str, season: int):
    return _gee_dir(cfg) / f"{cfg.region.name}_sar_{district}_{season}.parquet"


def _anchored_path(cfg):
    return get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_parcels_anchored.parquet"


def _anchor_stage(cfg) -> None:
    """Per-parcel fallback ladder (ADR-0025) → C-06 anchoring cols + fallback-rate report.

    The district-modal rung is computed here from this run's own CLEAN/PARTIAL
    anchors (no prior `parcels.parquet` exists for the pilot), so a
    district-season with zero optical/SAR success can't be modal-anchored and
    is flagged for exclusion (>40% rule, `03-PHASES.md`).
    """
    import json

    import numpy as np
    import pandas as pd
    import xarray as xr

    from pact.core.types import QualityFlag
    from pact.phenology.fallback import anchor_with_fallback, sowing_date_plausible

    parcels = _parcels(cfg)
    parcels["centroid_lon"] = parcels.geometry.centroid.x
    parcels["centroid_lat"] = parcels.geometry.centroid.y
    min_valid = float(cfg.gee.get("min_valid_pixel_frac", 0.2))
    chunks: list[pd.DataFrame] = []
    for drow in _district_polygons(cfg).itertuples():
        for season in (int(s) for s in cfg.region.seasons):
            district = drow.district
            sub = parcels[(parcels["district"] == district) & (parcels["season"] == season)]
            if sub.empty:
                continue
            cache = _gee_dir(cfg) / f"{cfg.region.name}_anchor_{district}_{season}.parquet"
            if cache.exists():
                _LOGGER.info("anchor: %s/%s cached, skipping fits", district, season)
                chunks.append(pd.read_parquet(cache))
                continue
            opt = pd.read_parquet(_opt_parquet(cfg, district, season))
            opt = opt[opt["valid_pixel_frac"] >= min_valid]
            sar = pd.read_parquet(_sar_parquet(cfg, district, season))
            gdd = xr.open_dataset(
                get_paths(cfg).processed / "meteo_daily" / f"{district}_{season}.nc"
            )["gdd_daily"]
            origin = pd.Timestamp(gdd["time"].values[0]).normalize()
            opt_by = {pid: g for pid, g in opt.groupby("parcel_id")}
            sar_by = {pid: g for pid, g in sar.groupby("parcel_id")}
            _LOGGER.info("anchor: %s/%s — %d parcels", district, season, len(sub))
            recs: list[dict] = []
            for pid in sub["parcel_id"]:
                o = opt_by.get(pid, opt.iloc[:0]).sort_values("acquisition_time")
                s = sar_by.get(pid, sar.iloc[:0]).sort_values("acquisition_time")
                # days since gdd's first date — monotonic, no Rabi year-wrap
                t_ndvi = (
                    (
                        pd.DatetimeIndex(o["acquisition_time"]).tz_localize(None).normalize()
                        - origin
                    ).days.to_numpy(dtype=float)
                    if len(o)
                    else np.empty(0)
                )
                vh = s[["acquisition_time", "gamma0_vh_db"]].copy()
                try:
                    sow, unc, qf = anchor_with_fallback(
                        t_ndvi, o["ndvi"].to_numpy(), gdd, vh, district, season, cfg
                    )
                    method = {0: "optical_fit", 1: "sar_fit", 2: "district_modal"}[int(qf)]
                except Exception:  # MissingDataError from the modal rung — no file yet
                    sow, unc, qf, method = None, float("nan"), None, "pending_modal"
                recs.append(
                    {
                        "parcel_id": pid,
                        "district": district,
                        "season": season,
                        "n_obs_opt": int(len(o)),
                        "n_obs_sar": int(len(s)),
                        "sowing_date_est": pd.Timestamp(sow) if sow else pd.NaT,
                        "sowing_uncertainty_days": unc,
                        "anchor_method": method,
                        "anchor_quality": pd.NA if qf is None else int(qf),
                    }
                )
            chunk = pd.DataFrame(recs)
            chunk["sowing_date_est"] = pd.to_datetime(chunk["sowing_date_est"])
            chunk["anchor_quality"] = chunk["anchor_quality"].astype("Int64")
            chunk.to_parquet(cache, index=False)
            chunks.append(chunk)

    adf = pd.concat(chunks, ignore_index=True)
    report: dict[str, dict] = {}
    for (district, season), g in adf.groupby(["district", "season"]):
        idx = g.index
        # T-114 defence-in-depth: these rows are already agronomic-window-gated
        # upstream (anchor_with_fallback), but filter locally too so no
        # implausible date can seed the district mode regardless of how a row
        # was anchored -- a local invariant, not one inherited from a caller.
        anchored = g.loc[g["anchor_method"].isin(["optical_fit", "sar_fit"]), "sowing_date_est"]
        anchored = anchored[anchored.map(lambda d, s=int(season): sowing_date_plausible(d, s, cfg))]
        modal = pd.to_datetime(anchored).dt.normalize().mode()
        pending = g.index[g["anchor_method"] == "pending_modal"]
        if len(modal) and len(pending):
            adf.loc[pending, "sowing_date_est"] = modal.iloc[0]
            adf.loc[pending, "anchor_method"] = "district_modal"
            adf.loc[pending, "anchor_quality"] = int(QualityFlag.FALLBACK)
        q = adf.loc[idx, "anchor_quality"]
        n_total = int(len(idx))
        n_fb = int((q == 2).sum())
        n_unanchored = int(adf.loc[idx, "sowing_date_est"].isna().sum())
        fb_rate = float((n_fb + n_unanchored) / n_total) if n_total else 1.0
        report[f"{district}_{season}"] = {
            "n_total": n_total,
            "n_clean": int((q == 0).sum()),
            "n_partial": int((q == 1).sum()),
            "n_fallback": n_fb,
            "n_unanchored": n_unanchored,
            "fallback_rate": round(fb_rate, 3),
            "exceeds_40pct_exclude": bool(fb_rate > 0.40),
        }

    out = parcels.merge(adf.drop(columns=["district", "season"]), on="parcel_id", how="left")
    out["state"] = out["district"].map(lambda d: _state_of(cfg, d))
    out.to_parquet(_anchored_path(cfg))
    rpath = get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_fallback_rate.json"
    rpath.write_text(json.dumps(report, indent=2))
    _LOGGER.info("anchor: fallback-rate report → %s\n%s", rpath.name, json.dumps(report, indent=2))


def _obs_parquet(cfg, modality: str, district: str, season: int):
    return _gee_dir(cfg) / f"{cfg.region.name}_obs_{modality}_{district}_{season}.parquet"


def _bag_cells(cfg) -> set[tuple[str, int]] | None:
    """`(district, season)` cells that carry a bag — or None if no bags file yet.

    Every district×season iterator below is filtered to this so a GEE export /
    anchor fit never runs for a cell the feature store would only build to feed
    an empty `BagDataset`. Drop `{region}_bags.parquet` to process every cell.
    """
    import pandas as pd

    p = get_paths(cfg).processed / "parcels" / f"{cfg.region.name}_bags.parquet"
    if not p.exists():
        return None
    b = pd.read_parquet(p, columns=["district", "season"])
    return set(zip(b["district"], b["season"].astype(int), strict=True))


def _iter_ds(cfg):
    cells = _bag_cells(cfg)
    for drow in _district_polygons(cfg).itertuples():
        for season in (int(s) for s in cfg.region.seasons):
            if cells is None or (drow.district, season) in cells:
                yield drow.district, season


def _thermaltime_stage(cfg) -> None:
    """Attach `tau_gdd` + `days_since_sowing` to each optical/SAR/met obs row (ADR-0007).

    **OBS-039 fix.** `met` previously never went through this stage at all —
    `_write_stage` built it straight from the daily meteo NetCDF with
    `tau_gdd` hardcoded to `np.nan`, unconditionally, no anchoring attempted.
    `met` has no per-parcel sowing anchor of its own (it's one synthetic
    district-scale pseudo-parcel, C-05: "values repeat per parcel"), so it is
    anchored to the district-season **modal** sowing date (ADR-0025 step 3,
    `phenology.fallback.district_modal_sowing`) — the same rung any parcel
    without a clean optical/SAR fit falls through to. A district-season with
    no eligible modal anchor leaves `met`'s `tau_gdd` null (unchanged
    behavior for that cell, logged) rather than fabricating one (R7).
    """
    import numpy as np
    import pandas as pd
    import xarray as xr

    from pact.core.exceptions import MissingDataError
    from pact.featurestore.schema import MET_FEATURES
    from pact.phenology.fallback import district_modal_sowing
    from pact.phenology.thermaltime import reindex_to_tau, thermal_time_axis

    anch = pd.read_parquet(_anchored_path(cfg)).set_index("parcel_id")
    for district, season in _iter_ds(cfg):
        gdd = xr.open_dataset(get_paths(cfg).processed / "meteo_daily" / f"{district}_{season}.nc")[
            "gdd_daily"
        ]
        sow = pd.to_datetime(anch["sowing_date_est"])
        for modality, src in (("opt", _opt_parquet), ("sar", _sar_parquet)):
            df = pd.read_parquet(src(cfg, district, season))
            df["tau_gdd"] = np.nan
            df["days_since_sowing"] = pd.NA
            for pid, g in df.groupby("parcel_id"):
                s = sow.get(pid)
                if pd.isna(s):
                    continue
                tau = thermal_time_axis(s.date(), gdd)
                taued = reindex_to_tau(g, tau)
                df.loc[g.index, "tau_gdd"] = taued["tau_gdd"].to_numpy()
                acq = pd.DatetimeIndex(g["acquisition_time"]).tz_localize(None).normalize()
                df.loc[g.index, "days_since_sowing"] = (acq - pd.Timestamp(s)).days
            out = _obs_parquet(cfg, modality, district, season)
            df.to_parquet(out, index=False)
            n_tau = int(df["tau_gdd"].notna().sum())
            _LOGGER.info(
                "thermaltime: %s/%s/%s — %d/%d rows anchored → %s",
                modality,
                district,
                season,
                n_tau,
                len(df),
                out.name,
            )

        md = (
            xr.open_dataset(get_paths(cfg).processed / "meteo_daily" / f"{district}_{season}.nc")
            .to_dataframe()
            .reset_index()
        )
        md = md.dropna(subset=list(MET_FEATURES))  # last day's precip_mm can be absent
        met = md[["time", *MET_FEATURES]].rename(columns={"time": "acquisition_time"})
        met["parcel_id"] = f"{district}__district_met"
        try:
            modal_sow = district_modal_sowing(district, season, cfg, parcels=anch.reset_index())
        except MissingDataError:
            _LOGGER.info(
                "thermaltime: met/%s/%s — no eligible district-modal sowing anchor, "
                "tau_gdd stays null",
                district,
                season,
            )
            met["tau_gdd"] = np.nan
            met["days_since_sowing"] = pd.NA
        else:
            tau = thermal_time_axis(modal_sow, gdd)
            taued = reindex_to_tau(met, tau)
            met["tau_gdd"] = taued["tau_gdd"].to_numpy()
            acq = pd.DatetimeIndex(met["acquisition_time"]).tz_localize(None).normalize()
            met["days_since_sowing"] = (acq - pd.Timestamp(modal_sow)).days
        out = _obs_parquet(cfg, "met", district, season)
        met.to_parquet(out, index=False)
        n_tau = int(met["tau_gdd"].notna().sum())
        _LOGGER.info(
            "thermaltime: met/%s/%s — %d/%d rows anchored → %s",
            district,
            season,
            n_tau,
            len(met),
            out.name,
        )


def _references_stage(cfg) -> None:
    """Provisional peer/self residuals — single train mask (all pilot parcels = train).

    ponytail: no real P4 folds exist (T-053/T-054); every parcel is 'train'. The
    leakage guarantee `build_neighbourhoods` enforces still holds by construction
    — it's just that the fold is the whole pilot. Superseded by the fold-based rerun.
    """
    import numpy as np
    import pandas as pd

    from pact.references.neighbours import build_neighbourhoods
    from pact.references.peer import peer_reference, peer_residual
    from pact.references.selfref import fit_early_trajectory, self_residual

    cutoff = float(cfg.references.self_ref_tau_cutoff_gdd)
    anch = pd.read_parquet(_anchored_path(cfg))
    resid_cols = {
        "opt": {"ndvi": "peer_resid_ndvi", "ndre1": "peer_resid_ndre"},
        "sar": {
            "gamma0_vv_db": "peer_resid_gamma0_vv_db",
            "gamma0_vh_db": "peer_resid_gamma0_vh_db",
        },
    }
    for district, season in _iter_ds(cfg):
        pcl = anch[(anch["district"] == district) & (anch["season"] == season)].copy()
        sowing = pd.to_datetime(pcl.set_index("parcel_id")["sowing_date_est"])
        train_mask = np.ones(len(pcl), dtype=bool)
        neigh = build_neighbourhoods(pcl, sowing, fold_id=0, train_mask=train_mask)
        for modality in ("opt", "sar"):
            df = pd.read_parquet(_obs_parquet(cfg, modality, district, season))
            if "peer_resid_ndvi" in df.columns or "peer_resid_gamma0_vv_db" in df.columns:
                _LOGGER.info(
                    "references: %s/%s/%s already done, skipping", modality, district, season
                )
                continue
            if modality == "opt":  # ndre1 mean isn't in the fetch parquet — cheap here
                df["ndre1"] = (df["b8a"] - df["b05"]) / (df["b8a"] + df["b05"])
            base = list(resid_cols[modality])
            obs = df[["parcel_id", "tau_gdd", *base]].copy()
            ref = peer_reference(obs, neigh)
            pres = peer_residual(obs, ref, base)
            for src, dst in resid_cols[modality].items():
                df[dst] = pres[src].to_numpy()
            if modality == "opt":
                df["self_resid_ndvi"] = np.nan
                for _pid, g in df.groupby("parcel_id"):
                    gg = g.dropna(subset=["tau_gdd"])
                    if len(gg) < 2:
                        continue
                    try:
                        fit = fit_early_trajectory(gg[["tau_gdd", "ndvi"]], cutoff)
                        df.loc[gg.index, "self_resid_ndvi"] = self_residual(
                            gg[["tau_gdd", "ndvi"]], fit
                        )["ndvi"].to_numpy()
                    except Exception:  # <2 early-window rows — leave NaN (permitted)
                        pass
            df.to_parquet(_obs_parquet(cfg, modality, district, season), index=False)
            _LOGGER.info("references: %s/%s/%s — residuals written", modality, district, season)


def _optical_indices(df) -> dict:
    """The 9 non-NDVI C-05 optical indices from band means, via the vetted formulas."""
    import xarray as xr

    from pact.preprocess_optical import indices as ix

    def da(col: str):
        return xr.DataArray(df[col].to_numpy())

    return {
        "evi2": ix.evi2(da("b08"), da("b04")).to_numpy(),
        "cire": ix.cire(da("b07"), da("b05")).to_numpy(),
        "ndre1": ix.ndre1(da("b8a"), da("b05")).to_numpy(),
        "ndre2": ix.ndre2(da("b8a"), da("b06")).to_numpy(),
        "redsi": ix.redsi(da("b07"), da("b05"), da("b04")).to_numpy(),
        "psri": ix.psri(da("b04"), da("b02"), da("b06")).to_numpy(),
        "ari": ix.ari(da("b03"), da("b05")).to_numpy(),
        "ndwi": ix.ndwi(da("b03"), da("b8a")).to_numpy(),
        "ndmi": ix.ndmi(da("b8a"), da("b11")).to_numpy(),
    }


def _write_stage(cfg) -> None:
    """Assemble C-05 rows for all three modalities and write the partitioned store."""
    import numpy as np
    import pandas as pd

    from pact.featurestore.schema import MET_FEATURES, OPT_FEATURES, SAR_FEATURES
    from pact.featurestore.writer import write_parcel_obs

    anch = pd.read_parquet(_anchored_path(cfg)).set_index("parcel_id")
    aq = anch["anchor_quality"].fillna(2).astype(int)
    all_feats = [*SAR_FEATURES, *OPT_FEATURES, *MET_FEATURES]
    frames: list[pd.DataFrame] = []

    for district, season in _iter_ds(cfg):
        state = _state_of(cfg, district)
        # --- optical (drop rows with a band mean outside C-05's [0, 1.6] —
        #     bright-target / shadow-edge pixels GEE's SCL mask missed;
        #     ADR-0028 quarantine, not clip)
        o = pd.read_parquet(_obs_parquet(cfg, "opt", district, season))
        bands = list(_S2_BANDS_L)
        n0 = len(o)
        o = o[o[bands].ge(0.0).all(axis=1) & o[bands].le(1.6).all(axis=1)].reset_index(drop=True)
        if n0 - len(o):
            _LOGGER.info(
                "write: %s/%s dropped %d opt rows outside band [0,1.6]",
                district,
                season,
                n0 - len(o),
            )
        o = o.assign(**_optical_indices(o))
        o["modality"] = "opt"
        # --- sar (drop γ⁰ outside C-05's [-35, 5] dB — GEE σ⁰ noise, ADR-0028
        #     quarantine not clip; the anchor stage's parquets predate the
        #     equivalent guard now in fetch_sar_obs)
        s = pd.read_parquet(_obs_parquet(cfg, "sar", district, season))
        s = s[s["gamma0_vv_db"].between(-35, 5) & s["gamma0_vh_db"].between(-35, 5)].reset_index(
            drop=True
        )
        vv_lin, vh_lin = 10 ** (s["gamma0_vv_db"] / 10), 10 ** (s["gamma0_vh_db"] / 10)
        s["vh_vv_ratio"] = vh_lin / vv_lin
        s["rvi"] = 4 * vh_lin / (vv_lin + vh_lin)
        s["dpsvi"] = np.nan  # C-05 NaN-permitted; not derived in the provisional pilot
        s["layover_shadow_frac"] = 0.0  # flat alluvial plain (ADR-0003 amendment note)
        s["pass_direction_code"] = s["pass_direction"].map({"asc": 0.0, "desc": 1.0})
        s["modality"] = "sar"
        # --- met (district-scale, one synthetic parcel_id — C-05 "values repeat per parcel")
        # tau_gdd/days_since_sowing come from `_thermaltime_stage`'s district-modal
        # anchoring (OBS-039 fix) — no longer hardcoded null here.
        met = pd.read_parquet(_obs_parquet(cfg, "met", district, season))
        met["modality"] = "met"

        for part in (o, s, met):
            part["state"], part["district"], part["season"] = state, district, season
            part["acquisition_time"] = pd.to_datetime(part["acquisition_time"], utc=True)
            part["is_available"] = True
            qf = part["parcel_id"].map(aq).fillna(2).astype(int).to_numpy()
            part["quality_flag"] = 0 if part is met else qf
            for col in all_feats:
                if col not in part:
                    part[col] = np.nan
            # a permitted-NaN feature that's actually NaN needs quality_flag > 0
            own = {"opt": OPT_FEATURES, "sar": SAR_FEATURES, "met": MET_FEATURES}[
                part["modality"].iloc[0]
            ]
            nan_any = part[own].isna().any(axis=1).to_numpy().astype(int)
            part["quality_flag"] = np.maximum(part["quality_flag"], nan_any)
            part["obs_id"] = (
                part["parcel_id"].astype(str)
                + "_"
                + part["modality"]
                + "_"
                + part["acquisition_time"].dt.strftime("%Y%m%dT%H%M%S")
            )
        frames += [o, s, met]

    keys = [
        "obs_id",
        "parcel_id",
        "state",
        "district",
        "season",
        "modality",
        "acquisition_time",
        "tau_gdd",
        "days_since_sowing",
        "quality_flag",
        "is_available",
    ]
    full = pd.concat(frames, ignore_index=True)[keys + all_feats]
    full["days_since_sowing"] = full["days_since_sowing"].astype("Int64")
    write_parcel_obs(full, get_paths(cfg))
    _LOGGER.info(
        "write: %d rows (%s) → feature store",
        len(full),
        full["modality"].value_counts().to_dict(),
    )


def _validate_stage(cfg) -> None:
    """`assert_valid` every partition of the store just written."""
    from pact.featurestore.reader import read_parcel_obs
    from pact.featurestore.validate import assert_valid, validate_parcel_obs

    for district, season in _iter_ds(cfg):
        df = read_parcel_obs(get_paths(cfg), districts=[district], seasons=[season])
        rep = validate_parcel_obs(df)
        _LOGGER.info(
            "validate: %s/%s — %d rows, %s",
            district,
            season,
            len(df),
            "VALID" if rep.is_valid else [str(v) for v in rep.violations],
        )
        assert_valid(df)
    _LOGGER.info("validate: all partitions pass C-05")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="pilot_ph")
    ap.add_argument("--stage", choices=(*_STAGES, "all"), default="all")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    cfg = load_config(overrides=[f"region={args.region}"])
    if not cfg.region.get("provisional"):
        raise SystemExit(f"{args.region} is not a provisional pilot config — refusing to run.")

    stages = _STAGES if args.stage == "all" else (args.stage,)
    for stage in stages:
        _LOGGER.info("=== stage: %s ===", stage)
        if stage == "optical":
            _fetch_stage(cfg, "optical")
        elif stage == "sar":
            _fetch_stage(cfg, "sar")
        elif stage == "meteo":
            _meteo_stage(cfg)
        elif stage == "anchor":
            _anchor_stage(cfg)
        elif stage == "thermaltime":
            _thermaltime_stage(cfg)
        elif stage == "references":
            _references_stage(cfg)
        elif stage == "write":
            _write_stage(cfg)
        elif stage == "validate":
            _validate_stage(cfg)


if __name__ == "__main__":
    main()
