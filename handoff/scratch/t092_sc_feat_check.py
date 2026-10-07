# ruff: noqa  (scratch script, not linted)
import time

import pandas as pd
import torch  # noqa: F401

from pact.core.config import load_config
from pact.core.paths import get_paths
from pact.featurestore.reader import read_parcel_obs
from pact.models.baselines import bag_temporal_aggregate_features
from pact.models.shortcut import SC1_WEATHER_ONLY_FEATURES as W
from pact.models.shortcut import SC4_METADATA_ONLY_FEATURES as M

cfg = load_config(overrides=["region=slice1_karnataka"])
paths = get_paths(cfg)
bags = pd.read_parquet("data/processed/parcels/slice1_karnataka_bags.parquet").set_index("bag_id")
obs = read_parcel_obs(paths, districts=sorted(bags.district.unique()))
for name, cols in (("SC1 weather", W), ("SC4 metadata", M)):
    t = time.time()
    f = bag_temporal_aggregate_features(bags, obs, feature_cols=tuple(cols))
    nn = f.drop(columns=[c for c in f if c.startswith("n_obs")]).notna().mean()
    print(
        f"{name}: {len(cols)} cols -> {f.shape[1]} features x {len(f)} bags in {time.time() - t:.0f}s; "
        f"all-NaN features: {(nn == 0).sum()}/{len(nn)}; n_obs cols: {[c for c in f if c.startswith('n_obs')]}"
    )
    print("   cols:", list(cols))
