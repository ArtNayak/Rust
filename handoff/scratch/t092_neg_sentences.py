# ruff: noqa  (scratch script, not linted)
import re
from pathlib import Path

import pandas as pd

from pact.groundtruth import extract as ex

b = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet")
rec = pd.read_parquet("data/interim/groundtruth/records_geocoded.parquet").set_index("record_id")
N = b[~b.label_binary]
for r in N.sort_values(["season", "district"]).itertuples():
    issue, seq = r.record_id.rsplit("_", 1)
    seq = int(seq)
    pdf = Path("data/raw/groundtruth/newsletters") / issue
    text = ex._pdf_text(pdf)
    secs = ex._split_sections(text)
    tabs = ex._extract_location_tables(pdf)
    i = 0
    found = None
    for state, body in secs:
        trs = tabs.get(state, [])
        n = len(trs) if trs else max(1, len(ex._districts_in(body)))
        if i <= seq < i + n:
            found = (state, body)
            break
        i += n
    print("=" * 110)
    print(
        f"{r.bag_id}  {r.district} season={r.season} sev={r.label_severity} is_positive={r.is_positive} window={r.date_start}..{r.date_end}"
    )
    print(
        f"  record: rust_type={rec.loc[r.record_id, 'rust_type']} severity_raw={rec.loc[r.record_id, 'severity_raw']} survey_date={rec.loc[r.record_id, 'survey_date']}"
    )
    if not found:
        print("  !! could not locate section")
        continue
    state, body = found
    print(f"  section state={state!r}")
    for s in re.split(r"(?<=[.!?])\s+", body):
        low = s.lower()
        if "rust" in low or r.district.lower()[:5] in low:
            tag = ("NEG" if ex._NEGATION_RE.search(low) else "") + (
                "+CUE" if ex._POSITIVE_CUE_RE.search(low) else ""
            )
            print(f"   [{tag or '-'}] {' '.join(s.split())[:330]}")
