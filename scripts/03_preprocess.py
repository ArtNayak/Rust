"""M03–M05 acquisition + preprocessing runner (thin CLI — 01-ARCHITECTURE.md §6).

Drives the existing module entry points in order for a region config:
`search_s1/s2` → `build_inventory` → `acquire_dem` → `download_scenes` →
`preprocess_sar.chain.process_batch` → `preprocess_optical.chain.process_batch`
→ `phenophase_composite` (one per district-season, windowed medians stacked).

Filed under T-107 (Gate G2 fallback b — provisional Punjab/Haryana subset
pilot). Every artifact it produces is provisional (see `PROGRESS.md` T-107).

Resumable: each stage reads/writes `data/interim/inventory/<region>_inventory.parquet`
and the module runners skip rows already marked done. Run one stage at a time
(`--stage download`) or all (`--stage all`, default).

Usage:
    uv run python scripts/03_preprocess.py --region pilot_ph --stage all
    uv run python scripts/03_preprocess.py --region pilot_ph --stage inventory
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import unicodedata
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio
from rasterio.warp import transform_geom
from rasterio.windows import Window, from_bounds
from shapely.geometry import mapping, shape

from pact.acquisition.download import download_scenes
from pact.acquisition.inventory import build_inventory
from pact.acquisition.revisit import revisit_report, revisit_statistics
from pact.acquisition.stac import search_s1, search_s2
from pact.core.config import load_config
from pact.core.exceptions import PactError
from pact.core.logging import get_logger
from pact.core.paths import get_paths
from pact.preprocess_optical.chain import process_scene as optical_process_scene
from pact.preprocess_optical.composites import phenophase_composite
from pact.preprocess_sar.chain import process_scene as sar_process_scene
from pact.preprocess_sar.dem import acquire_dem

_LOGGER = get_logger(__name__)
_STAGES = ("inventory", "dem", "download", "sar", "composite")


def _normalize_name(name: str) -> str:
    """Strip diacritics for state-name matching (geoBoundaries spells some
    with them, e.g. "Himāchal Pradesh"; region configs don't)."""
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")


def _district_polygons(cfg) -> gpd.GeoDataFrame:
    """The region config's districts, as EPSG:4326 polygons from geoBoundaries.

    India has more than one district sharing a bare name across states (found
    live, 2026-09-13: "Bilaspur" exists in both Himachal Pradesh and
    Chhattisgarh; `district.geojson`'s `shapeName` carries no state). A name
    matching more than one polygon is disambiguated via
    `cfg.region.district_states[name]` -- the polygon whose centroid falls
    inside that state's boundary (`state.geojson`) is kept, the rest
    dropped. **Raises** if a name is ambiguous with no configured state
    (never silently picks one -- ADR-0028 spirit) or if the configured
    state itself doesn't resolve to a boundary.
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
    """Rabi `season` S2/S1 window from the region config's explicit month-days."""
    sm, sd = (int(x) for x in str(cfg.region.season_window.start_month_day).split("-"))
    em, ed = (int(x) for x in str(cfg.region.season_window.end_month_day).split("-"))
    return date(season, sm, sd), date(season + 1, em, ed)


def _phenophase_of(acq: date, season: int, cfg) -> str | None:
    """Which `cfg.features.phenophase_windows` window `acq` falls in (Rabi wraps the year)."""
    for name, (s_md, e_md) in cfg.features.phenophase_windows.items():
        sm, sd = (int(x) for x in str(s_md).split("-"))
        em, ed = (int(x) for x in str(e_md).split("-"))
        s0 = date(season if sm >= 6 else season + 1, sm, sd)
        e0 = date(season if em >= 6 else season + 1, em, ed)
        if s0 <= acq <= e0:
            return name
    return None


def _decimate(inv: pd.DataFrame, cfg) -> pd.DataFrame:
    """Cap scenes per (district, season) — pilot disk budget (see pilot_ph.yaml).

    Optical: **per (MGRS tile, phenophase window)** — a large district spans
    up to 4 tiles (T-107), and the wheat-mask composite needs every Rabi
    phenophase window covered so the phenology trajectory survives (T-108).
    SAR: evenly spaced across the season.
    """
    n_per_tile = int(cfg.region.max_optical_per_tile)
    n_sar = int(cfg.region.max_sar_per_season)
    keep: list[pd.DataFrame] = []
    for (_, season, sensor), grp in inv.groupby(["district", "season", "sensor"], sort=False):
        if sensor == "optical":
            g = grp.assign(
                _win=[_phenophase_of(d, int(season), cfg) for d in grp["acquisition_time"].dt.date]
            )
            for _, sub in g[g["_win"].notna()].groupby(["tile_id", "_win"]):
                keep.append(
                    sub.sort_values("cloud_cover_pct", na_position="last")
                    .head(n_per_tile)
                    .drop(columns="_win")
                )
        else:  # SAR
            grp = grp.sort_values("acquisition_time")
            step = max(1, len(grp) // n_sar)
            keep.append(grp.iloc[::step].head(n_sar))
    return pd.concat(keep, ignore_index=True)


def _inv_path(cfg) -> Path:
    return get_paths(cfg).interim / "inventory" / f"{cfg.region.name}_inventory.parquet"


def _write_inv(inv: pd.DataFrame, path: Path) -> None:
    """Persist C-04 as GeoParquet — `footprint` (Polygon, EPSG:4326) is geometry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    gpd.GeoDataFrame(inv, geometry="footprint", crs="EPSG:4326").to_parquet(path)


def _read_inv(path: Path) -> gpd.GeoDataFrame:
    return gpd.read_parquet(path)


# ponytail: the district×season search loop below is the one bit of real glue
# here. If the pilot graduates to the full multi-district run, it should move to
# an `acquisition` module function with a 02-MODULES.md entry — not stay a script.
def stage_inventory(cfg) -> None:
    """Search every (district, season) and write the C-04 inventory.

    Checkpointed **per district** to `<region>_inventory_full.parquet`: a
    crash partway through only loses the in-flight district's searches, not
    the whole run. (Live incident, 2026-09-12: a mid-loop CDSE 403 lost all
    51 already-completed district-season searches because this used to
    write only once, at the very end — see `PROGRESS.md` "Live incident".)
    A district already present in that file on start is skipped.
    """
    districts = _district_polygons(cfg)
    full_path = _inv_path(cfg).with_name(f"{cfg.region.name}_inventory_full.parquet")

    frames: list[pd.DataFrame] = []
    done: set[str] = set()
    if full_path.exists():
        frames.append(_read_inv(full_path))
        done = set(frames[0]["district"].unique())
        _LOGGER.info("inventory: resuming, %d district(s) already done", len(done))

    for _, drow in districts.iterrows():
        if drow["district"] in done:
            continue
        for season in cfg.region.seasons:
            start, end = _season_window(cfg, int(season))
            aoi = drow.geometry
            scenes = [*search_s1(aoi, start, end, cfg), *search_s2(aoi, start, end, cfg)]
            inv = build_inventory(scenes)
            inv["district"] = drow["district"]
            inv["season"] = int(season)
            frames.append(inv)
            _LOGGER.info(
                "inventory: %s %s-%s -> %d scene(s)",
                drow["district"],
                season,
                int(season) + 1,
                len(inv),
            )
        # Checkpoint after every district, not just at the very end.
        partial = pd.concat(frames, ignore_index=True)
        partial = partial.drop_duplicates(subset="scene_id", keep="first").reset_index(drop=True)
        _write_inv(partial, full_path)

    full = pd.concat(frames, ignore_index=True)
    # A scene straddling both districts appears twice; keep the first tag (C-04
    # PK is scene_id). Recorded as a known simplification in the re-eval.
    full = full.drop_duplicates(subset="scene_id", keep="first").reset_index(drop=True)

    out = _inv_path(cfg)
    # The revisit report (criterion 2) is computed on the FULL inventory — real
    # gap statistics — while only the decimated set is downloaded (disk budget).
    # (full_path was already written per-district above; no need to rewrite it.)
    report = revisit_report(full)
    by_ds = revisit_statistics(full, ["district", "season"])
    report["by_district_season"] = by_ds.to_dict("records")
    report["n_scenes_full"] = len(full)
    report["provisional"] = True
    report_path = out.with_name(f"{cfg.region.name}_revisit_report.json")
    report_path.write_text(json.dumps(report, indent=2, default=str))

    inv = _decimate(full, cfg)
    _write_inv(inv, out)
    _LOGGER.info(
        "inventory: %d scene(s) full -> revisit report; %d kept after decimation -> %s",
        len(full),
        len(inv),
        out,
    )


def _dem_path(cfg, district: str) -> Path:
    return get_paths(cfg).interim / f"{cfg.region.name}_{district}_dem.tif"


def stage_dem(cfg) -> None:
    """One DEM per district, not one region-wide mosaic.

    Live incident, 2026-09-13: `acquire_dem` on the whole region's unioned
    AOI merges every fetched tile into a single raster spanning the
    *bounding box of the union* -- for a scattered multi-district region
    (`primary.yaml`: 19 districts, Himachal Pradesh to Karnataka, ~2000km
    apart) that bbox covers nearly all of India between them: a
    multi-billion-pixel, ~17GB+ (and climbing) mosaic that is almost
    entirely empty space, and `rasterio_merge` builds it as an in-memory
    array first -- a real memory risk too, not just disk. `tiles_for_aoi`'s
    per-part fix (same incident) bounds which tiles get *fetched*; this
    bounds what gets *merged*, by running `acquire_dem` once per district
    (each a small, local AOI) instead of once for the whole region.
    Checkpointed per district (skip if already built) -- same granularity
    as `stage_inventory`'s fix.
    """
    districts = _district_polygons(cfg)
    for _, drow in districts.iterrows():
        district = drow["district"]
        dest = _dem_path(cfg, district)
        if dest.exists():
            _LOGGER.info("dem: %s already built, skipping", district)
            continue
        res = acquire_dem(drow.geometry, dest, cfg)
        meta = {
            "path": str(res.path),
            "n_void_pixels": res.n_void_pixels,
            "n_filled_pixels": res.n_filled_pixels,
            "quarantined_tiles": res.quarantined_tiles,
            "aoi_geojson": mapping(drow.geometry),
            "provisional": True,
        }
        meta_path = dest.with_name(f"{cfg.region.name}_{district}_dem.json")
        meta_path.write_text(json.dumps(meta, indent=2, default=str))
        _LOGGER.info(
            "dem: %s -> %s (%d void, %d filled)",
            district,
            res.path,
            res.n_void_pixels,
            res.n_filled_pixels,
        )


def stage_download(cfg) -> None:
    inv = _read_inv(_inv_path(cfg))
    # Checkpoint after every scene, not once at the end -- same fix as
    # stage_inventory's per-district checkpoint (Live incident, 2026-09-13),
    # finer-grained here because a single scene can take minutes and this
    # stage has hundreds of them.
    inv = download_scenes(
        inv, get_paths(cfg).raw, cfg, checkpoint=lambda snap: _write_inv(snap, _inv_path(cfg))
    )
    _write_inv(inv, _inv_path(cfg))
    _LOGGER.info("download: %s", inv["download_status"].value_counts().to_dict())


# Per-scene (not process_batch) so each raw .zip is deleted the moment its
# scene is preprocessed — the interim GeoTIFFs alone are ~3 GB/scene and the
# pilot disk budget can't hold all 48 raws + all 48 outputs at once. Keeps
# process_batch's contract: PactError → quarantine that row, never abort;
# inventory checkpointed after every scene (resumable).
def _process_sensor(
    cfg, sensor: str, process_one, limit: int | None = None, rows=None, post=None
) -> None:
    inv = _read_inv(_inv_path(cfg))
    raw_dir = get_paths(cfg).raw / sensor
    scol = "sar_status" if sensor == "sar" else "opt_status"
    ocol = "sar_output_path" if sensor == "sar" else "opt_output_path"
    rcol = "sar_quarantine_reason" if sensor == "sar" else "opt_quarantine_reason"

    # Only untouched rows (status still null); `done`/`quarantined`/`skipped`
    # are all left alone on a re-run.
    todo = list(inv.index[(inv["sensor"] == sensor) & inv[scol].isna()])
    if rows is not None:
        todo = [i for i in todo if i in set(rows)]
    if limit is not None:
        todo = todo[:limit]
    for i in todo:
        sid = str(inv.at[i, "scene_id"])
        zf = raw_dir / f"{sid}.zip"
        try:
            out = process_one(zf, str(inv.at[i, "district"]))
            if post is not None:
                post(out)  # e.g. clip to AOI before the next 7 GB scene lands
            inv.at[i, scol], inv.at[i, ocol], inv.at[i, rcol] = "done", str(out), None
            # drop the raw .zip AND the .SAFE dir process_scene extracts from it
            # (~1 GB each, idempotent-skip means they pile up otherwise) — only
            # on success; kept on failure for debugging.
            zf.unlink(missing_ok=True)
            shutil.rmtree(raw_dir / f"{sid}.SAFE", ignore_errors=True)
        except PactError as exc:
            inv.at[i, scol] = "quarantined"
            inv.at[i, rcol] = exc.reason_code or f"{sensor}_process_failed"
            _LOGGER.info("%s: quarantined %s (%s)", sensor, sid, inv.at[i, rcol])
        except Exception as exc:  # noqa: BLE001 - one bad scene never aborts the batch
            inv.at[i, scol] = "quarantined"
            inv.at[i, rcol] = f"{type(exc).__name__}: {exc}"[:200]
            _LOGGER.warning("%s: quarantined %s (%s)", sensor, sid, inv.at[i, rcol])
        _write_inv(inv, _inv_path(cfg))  # checkpoint per scene
    _LOGGER.info("%s: %s", sensor, inv.loc[inv["sensor"] == sensor, scol].value_counts().to_dict())


def stage_sar(cfg_sar) -> None:
    # Criterion 3 (SAR chain deterministic + γ⁰ plausible) needs a handful of
    # scenes, not all 16 — and a geocoded GRD interim is ~3.5 GB on disk.
    limit = int(cfg_sar.region.get("sar_process_limit", 6))
    # DEM is now one file per district (stage_dem, Live incident 2026-09-13),
    # not one region-wide mosaic -- select the right one per scene.
    _process_sensor(
        cfg_sar,
        "sar",
        lambda zf, district: sar_process_scene(zf, _dem_path(cfg_sar, district), cfg_sar),
        limit=limit,
    )


# ponytail: bbox clip (OBS-023), not the exact polygon — a composite over a
# slightly-larger-than-district rectangle is harmless (the classifier only
# samples at label points inside the district). Exact-polygon clip if a
# downstream consumer ever needs the geometry tight.
def _clip_tif_to_aoi(path: Path, aoi_geom, aoi_crs: str) -> None:
    """Shrink an interim GeoTIFF in place to `aoi_geom`'s bounding box.

    A processed S2 scene is a full ~110 km MGRS tile (~7 GB); a P/H district
    is a few % of that. Read only the AOI window and rewrite — ~5–8× smaller.
    A scene whose MGRS tile does not overlap the district at all (search
    returned it for a neighbouring district-season) is deleted, not kept.
    """
    with rasterio.open(path) as src:
        g = transform_geom(aoi_crs, src.crs.to_string(), mapping(aoi_geom))
        minx, miny, maxx, maxy = shape(g).bounds
        win = from_bounds(minx, miny, maxx, maxy, src.transform).round_offsets().round_lengths()
        try:
            win = win.intersection(Window(0, 0, src.width, src.height))
        except rasterio.errors.WindowError:
            src.close()
            path.unlink(missing_ok=True)
            _LOGGER.info("clip: %s does not overlap the district AOI — dropped", path.name)
            return
        data = src.read(window=win)
        prof = src.profile | {
            "height": int(win.height),
            "width": int(win.width),
            "transform": src.window_transform(win),
        }
        descs = src.descriptions
    tmp = path.with_suffix(".clip.tif")
    with rasterio.open(tmp, "w", **prof) as dst:
        dst.write(data)
        for i, d in enumerate(descs, 1):
            if d:
                dst.set_band_description(i, d)
    tmp.replace(path)


def stage_composite(cfg_opt) -> None:
    """Optical + composite, interleaved per district-season so peak disk stays

    bounded: process one district-season's S2 scenes, clip each to the district
    bbox (~7 GB → ~1 GB), build the median composite, delete the per-scene
    interims before the next district-season.
    """
    inv = _read_inv(_inv_path(cfg_opt))
    out_dir = get_paths(cfg_opt).interim / "composites"
    out_dir.mkdir(parents=True, exist_ok=True)
    dpolys = _district_polygons(cfg_opt).to_crs(str(cfg_opt.features.dst_crs))
    aoi_by_district = {r["district"]: r.geometry.buffer(1000.0) for _, r in dpolys.iterrows()}
    # sweep what a prior interrupted run left behind — interim GeoTIFFs (on
    # this fresh process no rioxarray handle holds them: Windows WinError 32
    # on in-run cleanup) and extracted .SAFE dirs (~1 GB each). Anything still
    # needed gets re-downloaded/reprocessed (status still null).
    # "*.tif*" not "*.tif" — also sweeps a "*.tif.tmp" / "*.clip.tif" an
    # interrupted or AV-locked write left behind. A surviving stale ".tif.tmp"
    # is what makes GDAL's next `open(tmp, "w")` hit "Deleting ... failed:
    # Permission denied" (Windows Defender briefly locks a just-written file)
    # and quarantine an otherwise-good scene.
    for stale in (get_paths(cfg_opt).interim / "sentinel2").glob("*.tif*"):
        try:
            stale.unlink(missing_ok=True)
        except OSError as exc:  # a killed process's handle / AV / OneDrive still holds it
            _LOGGER.warning("stale-sweep: could not remove %s (%s) — leaving it", stale.name, exc)
    for safe in (get_paths(cfg_opt).raw / "optical").glob("*.SAFE"):
        shutil.rmtree(safe, ignore_errors=True)
    opt = inv[inv["sensor"] == "optical"].copy()
    opt["_win"] = [
        _phenophase_of(d, int(s), cfg_opt)
        for d, s in zip(opt["acquisition_time"].dt.date, opt["season"], strict=True)
    ]
    # only phenophase windows present for EVERY district-season -- the mask
    # classifier needs an identical band set across all composites (T-108).
    per_ds = opt[opt["_win"].notna()].groupby(["district", "season"])["_win"].agg(set)
    common_windows: set[str] = set.intersection(*per_ds) if len(per_ds) else set()
    if common_windows != set(cfg_opt.features.phenophase_windows):
        _LOGGER.warning(
            "composite: phenophase windows common to all district-seasons = %s (of %s)",
            sorted(common_windows),
            list(cfg_opt.features.phenophase_windows),
        )
    for (district, season), grp in opt.groupby(["district", "season"]):
        target = out_dir / f"{district}_{season}.tif"
        if target.exists():
            _LOGGER.info("composite: %s/%s already built, skipping", district, season)
            continue
        aoi, crs = aoi_by_district[district], str(cfg_opt.features.dst_crs)
        # download this district-season's raws now, not all 24 up front — 24
        # * 1.2 GB doesn't leave room for a 7 GB interim to land afterwards.
        ds_inv = _read_inv(_inv_path(cfg_opt))
        if (ds_inv.loc[grp.index, "download_status"] != "done").any():

            def _checkpoint_ds(snap: pd.DataFrame, _ds_inv: pd.DataFrame = ds_inv) -> None:
                _ds_inv.update(snap)
                _write_inv(_ds_inv, _inv_path(cfg_opt))

            got = download_scenes(
                ds_inv.loc[grp.index].copy(),
                get_paths(cfg_opt).raw,
                cfg_opt,
                checkpoint=_checkpoint_ds,
            )
            ds_inv.update(got)
            _write_inv(ds_inv, _inv_path(cfg_opt))
        _process_sensor(
            cfg_opt,
            "optical",
            lambda zf, district: optical_process_scene(zf, cfg_opt),
            rows=grp.index,
            post=lambda out, a=aoi, c=crs: _clip_tif_to_aoi(out, a, c),
        )
        ds_rows = _read_inv(_inv_path(cfg_opt)).loc[grp.index]
        tifs = [
            Path(p)
            for p in ds_rows.loc[ds_rows["opt_status"] == "done", "opt_output_path"]
            if Path(p).exists()
        ]
        if not tifs:
            _LOGGER.warning("composite: %s/%s has 0 usable scenes, skipping", district, season)
            continue
        # already-done tifs from a prior interrupted run: clip if still full-size
        for t in tifs:
            if t.stat().st_size > 3_000_000_000:
                _clip_tif_to_aoi(t, aoi, crs)
        # group this district-season's interims into phenophase windows (T-108)
        acq_of = dict(
            zip(ds_rows["opt_output_path"], ds_rows["acquisition_time"].dt.date, strict=True)
        )
        win_tifs: dict[str, list[Path]] = {}
        for t in tifs:
            w = _phenophase_of(acq_of[str(t)], int(season), cfg_opt)
            if w in common_windows:
                win_tifs.setdefault(w, []).append(t)
        if set(win_tifs) != common_windows:
            _LOGGER.warning(
                "composite: %s/%s missing window(s) %s — skipping",
                district,
                season,
                common_windows - set(win_tifs),
            )
            continue
        comp = phenophase_composite(
            {w: win_tifs[w] for w in cfg_opt.features.phenophase_windows if w in common_windows},
            cfg_opt,
        )
        shutil.move(str(comp), target)  # move, not copy — no room for a second copy
        # best-effort: a lingering rioxarray handle can hold an interim on
        # Windows (WinError 32) — the next district-season's sweep clears it.
        for t in tifs:
            try:
                t.unlink(missing_ok=True)
            except PermissionError:
                _LOGGER.info("composite: %s still locked, will sweep next round", t.name)
        _LOGGER.info("composite: %s/%s <- %d scene(s) -> %s", district, season, len(tifs), target)


def stage_composite_gee(cfg_opt) -> None:
    """T-119 (ADR-0003 2nd amendment): GEE SCL-masked median seasonal composite
    per district-season — the wheat-mask / segmentation surface only (ADR-0008
    holds; never a modelling input). Writes the same `{district}_{season}.tif`
    `04_build_parcels` consumes, so it is a drop-in for `stage_composite` on the
    fallback-B slice. Not part of `--stage all` — explicit opt-in.
    """
    from pact.acquisition.gee import gee_seasonal_composite

    out_dir = get_paths(cfg_opt).interim / "composites"
    out_dir.mkdir(parents=True, exist_ok=True)
    dpolys = _district_polygons(cfg_opt)  # EPSG:4326
    for _, drow in dpolys.iterrows():
        for season in cfg_opt.region.seasons:
            target = out_dir / f"{drow['district']}_{int(season)}.tif"
            if target.exists():
                _LOGGER.info("composite_gee: %s/%s exists, skipping", drow["district"], season)
                continue
            start, end = _season_window(cfg_opt, int(season))
            gee_seasonal_composite(tuple(drow.geometry.bounds), start, end, cfg_opt, target)
            _LOGGER.info("composite_gee: %s/%s -> %s", drow["district"], season, target)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--region", default="pilot_ph")
    ap.add_argument("--stage", choices=(*_STAGES, "composite_gee", "all"), default="all")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    base = [f"region={args.region}"]
    cfg = load_config(overrides=base)
    # SAR and optical process_batch each read their own `cfg.features` group;
    # n_workers=1 forces the sequential path (the ProcessPoolExecutor path is
    # untested under Windows spawn — T-030 note).
    cfg_sar = load_config(overrides=[*base, "features=sar", "features.n_workers=1"])
    cfg_opt = load_config(overrides=[*base, "features=optical", "features.n_workers=1"])

    todo = _STAGES if args.stage == "all" else (args.stage,)
    for stage in todo:
        _LOGGER.info("=== stage: %s ===", stage)
        if stage == "inventory":
            stage_inventory(cfg_opt)  # _decimate reads cfg.features.phenophase_windows
        elif stage == "dem":
            stage_dem(cfg)
        elif stage == "download":
            stage_download(cfg)
        elif stage == "sar":
            stage_sar(cfg_sar)
        elif stage == "composite":
            stage_composite(cfg_opt)
        elif stage == "composite_gee":
            stage_composite_gee(cfg_opt)


if __name__ == "__main__":
    main()
