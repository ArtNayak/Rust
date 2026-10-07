# ruff: noqa  (scratch script, not linted)
import glob

import pandas as pd

r = pd.read_parquet("data/interim/groundtruth/records_geocoded.parquet")
n = r[r.rust_type == "none"].copy()
n["vf"] = pd.to_datetime(n.valid_from)
n["sd"] = pd.to_datetime(n.survey_date, errors="coerce")
print(
    "unparseable survey_date:",
    (n.survey_date.notna() & n.sd.isna()).sum(),
    n.survey_date[n.survey_date.notna() & n.sd.isna()].tolist(),
)
md = n.vf.dt.month * 100 + n.vf.dt.day
print(
    "none records:",
    len(n),
    "| valid_from range",
    n.vf.min().date(),
    n.vf.max().date(),
    "| survey_date non-null:",
    n.sd.notna().sum(),
)
print("valid_from month dist:", n.vf.dt.month.value_counts().sort_index().to_dict())
late = n[(md >= 115) & (md <= 630)].copy()
# feature-store coverage: partition dirs (any state)
fs = set()
for p in glob.glob("data/featurestore/parcel_obs/state=*/district=*/season=*"):
    parts = dict(x.split("=", 1) for x in p.replace("\\", "/").split("/") if "=" in x)
    fs.add((parts["district"], int(parts["season"])))
bags = pd.concat(
    [
        pd.read_parquet(f"data/processed/parcels/{x}_bags.parquet")
        for x in ("slice1_karnataka", "slice2_maharashtra")
    ]
)
bag_rec = set(bags.record_id)
late["season"] = late.season.astype("Int64")
late["fs_cover"] = [
    (d, int(s)) in fs if pd.notna(s) else False
    for d, s in zip(late.district, late.season, strict=False)
]
late["has_bag"] = late.record_id.isin(bag_rec)
late["geo"] = late.geocode_precision
print(
    f"\nnone records dated Jan15..Jun30 (by valid_from): {len(late)}  (survey_date-based, non-null only: {((n.sd.dt.month * 100 + n.sd.dt.day >= 115) & (n.sd.dt.month * 100 + n.sd.dt.day <= 630)).sum()})"
)
g = (
    late.groupby(["state", "district", "season", "geo"], dropna=False)
    .agg(
        n=("record_id", "size"),
        fs_cover=("fs_cover", "max"),
        has_bag=("has_bag", "max"),
        first=("vf", "min"),
        last=("vf", "max"),
    )
    .reset_index()
)
g["first"] = g["first"].dt.date
g["last"] = g["last"].dt.date
print(g.to_string())
print(
    "\nsummary: total",
    len(late),
    "| district-precision",
    (late.geo == "district").sum(),
    "| fs_cover",
    late.fs_cover.sum(),
    "| has_bag",
    late.has_bag.sum(),
)
late.drop(columns=["geometry"]).to_csv("scratch/t092_late_negatives.csv", index=False)
