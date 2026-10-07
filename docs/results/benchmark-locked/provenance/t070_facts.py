# ruff: noqa
import torch  # noqa: F401
import glob, hashlib, json
import pandas as pd
from omegaconf import OmegaConf
from pact.models.benchmark_b6 import BenchmarkB6, _b6_arch_kwargs
from pact.core.config import load_config

b6 = OmegaConf.load("configs/model/b6_benchmark.yaml")
m = BenchmarkB6(**_b6_arch_kwargs(b6))
n = sum(p.numel() for p in m.parameters())
nt = sum(p.numel() for p in m.parameters() if p.requires_grad)
print(
    f"B6 params: {n:,} (trainable {nt:,}); PACT target ~7.5M -> ratio {n / 7.5e6:.3f}; within +-15%: {abs(n / 7.5e6 - 1) <= 0.15}"
)
files = sorted(glob.glob("data/processed/splits/r*/fold_*.json"))
h = hashlib.sha256()
for f in files:
    j = json.load(open(f))
    j.pop("created_at", None)
    h.update(json.dumps(j, sort_keys=True).encode())
print("fold files:", len(files), "| content hash (created_at excluded):", h.hexdigest()[:16])
print(
    "bags sha256:",
    hashlib.sha256(
        open("data/processed/parcels/slice1_karnataka_bags.parquet", "rb").read()
    ).hexdigest()[:16],
)
import pyarrow.dataset as ds

t = (
    ds.dataset(
        "data/featurestore/parcel_obs/state=Karnataka", format="parquet", partitioning="hive"
    )
    .to_table(columns=["modality", "pass_direction_code", "relative_orbit"])
    .to_pandas()
)
sar = t[t.modality == "sar"]
print(
    "SAR rows:",
    len(sar),
    "| pass_direction_code:",
    sar.pass_direction_code.value_counts(dropna=False).to_dict(),
    "| relative_orbits:",
    sorted(sar.relative_orbit.dropna().unique().tolist()),
)
