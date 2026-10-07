"""Dated, evidenced corrections to extracted surveillance records — M02, T-127.

`extract.py` attributes a paragraph to whichever state header precedes it, so
a section can absorb another state's text (a Karnataka survey under the
`Maharashtra` header; a Karnataka table under the last, `Bihar`, header), and
it reads rust status per *section*, so one sentence can label every district
the section names. Those failures are found by reading the source PDF, not by
a rule — so the fix is a **data table** (`configs/data/groundtruth_
corrections.yaml`), each entry carrying a date, a reason and the verbatim
source quote that justifies it. Nothing here guesses a label:

- `fix`: selected records get absolute `set` values (`state`, `rust_type`,
  `severity_raw`). A changed `state` is **re-geocoded** and must resolve to
  district precision with no review flag, else this raises (R7). A record
  flipped to `none` gets severity 0 and the pipeline's own relaxed
  `negative_pool` (`negatives.build_relaxed_negatives`: season has a positive).
- `quarantine`: a label that cannot be repaired from the source (a run-on
  "sentence" that is not a negation, a district mentioned only in passing) is
  removed and returned with its `reason_code` — never silently dropped,
  never relabelled to a guess (R7, ADR-0028).
- `scope_annotations`: per-record `scope_inferred` flag for explicit
  negations — `True` when the sentence that negates rust names no district
  and the district scope comes from a neighbouring survey sentence.

Selectors assert `n_expected`, so a drifted extract fails loudly instead of
half-applying. Application is idempotent when run from the same pristine
records (the CLI keeps `records_geocoded_uncorrected.parquet` for that).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import geopandas as gpd
import numpy as np
import pandas as pd
import yaml

from pact.core.exceptions import PactError
from pact.groundtruth.geocode import geocode_survey_unit

_STAGE = "groundtruth.corrections"
_ACTIONS = {"fix", "quarantine"}
_SETTABLE = {"state", "rust_type", "severity_raw"}


def load_corrections(path: Path) -> dict[str, list[dict[str, Any]]]:
    """Read the corrections YAML -> corrections / scope_annotations / bag_exclusions lists."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        k: list(raw.get(k) or []) for k in ("corrections", "scope_annotations", "bag_exclusions")
    }


def _fail(msg: str, reason_code: str) -> PactError:
    return PactError(msg, stage=_STAGE, reason_code=reason_code)


def apply_corrections(
    records: gpd.GeoDataFrame,
    spec: dict[str, list[dict[str, Any]]],
    boundaries: gpd.GeoDataFrame,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Apply `spec` to `records` (C-01 shape). Returns `(corrected, quarantined)`.

    Args:
        records: C-01 records incl. `geometry`. Not modified.
        spec: `load_corrections`'s output.
        boundaries: `combine_boundary_levels()`'s output, for re-geocoding.

    Returns:
        `corrected` carries two extra columns: `correction_id` (str | None) and
        `scope_inferred` (bool | None — `None` means "not audited").
        `quarantined` is the removed rows plus `correction_id`, `reason_code`.

    Raises:
        PactError: unknown action / settable field, a selector that matches
            `!= n_expected` rows, an overlap between two corrections, a
            re-geocode that does not resolve at district precision, or a
            scope annotation that does not match exactly one record.
    """
    out = records.copy()
    out["correction_id"] = None
    out["scope_inferred"] = None
    quarantine_parts: list[pd.DataFrame] = []
    flipped_to_none: list[int] = []
    drop_idx: list[int] = []

    for c in spec["corrections"]:
        cid = c["id"]
        if c["action"] not in _ACTIONS:
            raise _fail(f"{cid}: unknown action {c['action']!r}", "unknown_action")
        mask = (out["issue_id"] == c["issue_id"]) & (out["state"] == c["state"])
        if c.get("districts"):
            mask &= out["district"].isin(c["districts"])
        hit = out.index[mask & out["correction_id"].isna()]
        if len(hit) != int(c["n_expected"]):
            raise _fail(
                f"{cid}: selector matched {len(hit)} unclaimed record(s), expected "
                f"{c['n_expected']} — the extract drifted or two corrections overlap.",
                "selector_count_mismatch",
            )
        out.loc[hit, "correction_id"] = cid
        if c["action"] == "quarantine":
            part = out.loc[hit].copy()
            part["reason_code"] = c["reason_code"]
            quarantine_parts.append(part)
            drop_idx.extend(hit)
            continue
        new = c["set"]
        if not set(new) <= _SETTABLE:
            raise _fail(f"{cid}: cannot set {set(new) - _SETTABLE}", "unsettable_field")
        for col, val in new.items():
            out.loc[hit, col] = val
        if "state" in new:
            for i in hit:
                res = geocode_survey_unit(
                    new["state"], str(out.at[i, "district"]), None, None, boundaries
                )
                if res is None or res[1].value != "district" or res[2] is not None:
                    raise _fail(
                        f"{cid}: record {out.at[i, 'record_id']} "
                        f"({out.at[i, 'district']!r}, {new['state']!r}) did not geocode to a "
                        f"clean district polygon: {res and (res[1].value, res[2])}",
                        "regeocode_failed",
                    )
                out.loc[i, "geometry"] = cast("Any", res[0])
                out.at[i, "geocode_precision"] = res[1].value
                out.at[i, "geocode_needs_review"] = False
                out.at[i, "geocode_review_reason"] = None
        if new.get("rust_type") == "none":
            out.loc[hit, ["severity_raw", "host_response", "variety"]] = None
            out.loc[hit, "severity_level"] = 0
            out.loc[hit, "severity_confidence"] = 1.0
            out.loc[hit, "cobb_pct"] = np.nan
            flipped_to_none.extend(hit)

    positive_seasons = set(out.loc[out["rust_type"] != "none", "season"])
    for i in flipped_to_none:
        out.at[i, "negative_pool"] = "relaxed" if out.at[i, "season"] in positive_seasons else None

    out = out.drop(index=drop_idx)  # annotations only apply to surviving records
    for a in spec["scope_annotations"]:
        m = out["record_id"] == a["record_id"]
        if int(m.sum()) != 1:
            raise _fail(
                f"scope annotation {a['record_id']!r} matched {int(m.sum())} records, expected 1 "
                "(quarantined, or not in the extract).",
                "annotation_match",
            )
        out.loc[m, "scope_inferred"] = bool(a["scope_inferred"])

    quarantined = (
        pd.concat(quarantine_parts)
        if quarantine_parts
        else pd.DataFrame(columns=[*out.columns, "reason_code"])
    )
    corrected = gpd.GeoDataFrame(out, geometry="geometry", crs=records.crs)
    return corrected, gpd.GeoDataFrame(quarantined, geometry="geometry", crs=records.crs)


def apply_bag_exclusions(
    bags: pd.DataFrame, exclusions: list[dict[str, Any]], region: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split `bags` into `(kept, excluded)` per the YAML's `bag_exclusions` for `region`.

    An exclusion removes a bag that cannot be evaluated, with a recorded `reason`
    (e.g. its parcels have no rows in the frozen feature store); it never relabels.
    `excluded` carries `exclusion_reason`/`exclusion_date`. A listed bag that is
    not in `bags` raises (the list drifted from the bag build).
    """
    mine = [e for e in exclusions if e["region"] == region]
    ids = {e["bag_id"] for e in mine}
    absent = ids - set(bags["bag_id"])
    if absent:
        raise _fail(
            f"bag_exclusions for {region}: not in bags: {sorted(absent)}", "exclusion_unknown_bag"
        )
    why = {e["bag_id"]: (e["reason"], str(e["date"])) for e in mine}
    excluded = bags[bags["bag_id"].isin(ids)].copy()
    excluded["exclusion_reason"] = excluded["bag_id"].map(lambda b: why[b][0])
    excluded["exclusion_date"] = excluded["bag_id"].map(lambda b: why[b][1])
    return bags[~bags["bag_id"].isin(ids)].reset_index(drop=True), excluded
