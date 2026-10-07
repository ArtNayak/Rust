# ruff: noqa  (scratch script, not linted)
"""T-092 Part A: label_binary contingency tables, Karnataka (slice 1). Scratch, one-off (R2)."""

import sys

import pandas as pd

from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.featurestore.reader import read_parcel_obs

cfg = load_config(overrides=["region=slice1_karnataka"])
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet")
bags["region"] = "brown_rust_belt"
obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
print("obs cols:", obs.columns.tolist()[:14], len(obs), file=sys.stderr)
obs = obs[obs["modality"].astype(str).isin(["sar", "opt", "optical"])]
dcol = next(c for c in ("acquisition_time",) if c in obs.columns)
obs = obs.assign(_d=pd.to_datetime(obs[dcol]).dt.tz_localize(None))
rows = []
for r in bags.itertuples():
    pids = set(r.parcel_ids)
    o = obs[(obs.district == r.district) & (obs.season == r.season) & obs.parcel_id.isin(pids)]
    o = o[(o._d >= pd.Timestamp(r.date_start)) & (o._d <= pd.Timestamp(r.date_end))]
    sar = o[o.modality.astype(str) == "sar"]
    orb = sar.relative_orbit.dropna().astype(float)
    rows.append(
        dict(
            bag_id=r.bag_id,
            orbit=int(orb.mode().iloc[0]) if len(orb) else -1,
            n_orbits=int(orb.nunique()),
            n_valid_obs=int(o._d.dt.normalize().nunique()),  # distinct acquisition days
            n_sar_days=int(sar._d.dt.normalize().nunique()),
        )
    )
b = bags.merge(pd.DataFrame(rows), on="bag_id")
b["obs_count_bin"] = pd.qcut(b.n_valid_obs, 3, duplicates="drop").astype(str)
out = []
for col in ["district", "region", "season", "orbit", "obs_count_bin"]:
    ct = pd.crosstab(b[col], b.label_binary).reindex(columns=[False, True], fill_value=0)
    ct.columns = ["neg(label_binary=0)", "pos(label_binary=1)"]
    ct["single_class"] = ct.min(axis=1) == 0
    print(f"\n== label_binary x {col} ==\n{ct.to_string()}")
b.drop(columns=["parcel_ids"]).to_csv("scratch/t092_bag_contingency.csv", index=False)
print("\nn_orbits per bag (SAR relative_orbit distinct):", b.n_orbits.value_counts().to_dict())
print(
    b[
        [
            "bag_id",
            "district",
            "season",
            "label_severity",
            "label_binary",
            "orbit",
            "n_valid_obs",
            "n_sar_days",
        ]
    ].to_string()
)
