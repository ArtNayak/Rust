"""Calibration — M15, T-062.

`p` is a predicted probability in `[0,1]`; `y` is already-binary ground
truth in `{0,1}` (same convention as `sklearn.calibration.calibration_curve`
and as T-061's `pr_auc`/`roc_auc`). Callers binarize severity themselves —
these are generic probability-calibration diagnostics, not severity-specific.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeAlias

import numpy as np
import pandas as pd

FloatArray: TypeAlias = "Sequence[float] | np.ndarray"


def reliability_curve(p: FloatArray, y: FloatArray, bins: int = 15) -> pd.DataFrame:
    """Per-bin mean predicted probability vs. empirical positive frequency.

    Bins are equal-width over `[0,1]`. An empty bin is omitted (no fabricated
    row) rather than reported with a NaN frequency.
    """
    p_arr, y_arr = np.asarray(p, dtype=float), np.asarray(y, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    # rightmost edge inclusive, so p == 1.0 lands in the last bin.
    bin_idx = np.clip(np.digitize(p_arr, edges[1:-1], right=True), 0, bins - 1)

    rows = []
    for b in range(bins):
        mask = bin_idx == b
        count = int(mask.sum())
        if count == 0:
            continue
        rows.append(
            {
                "bin_lower": edges[b],
                "bin_upper": edges[b + 1],
                "mean_predicted": float(p_arr[mask].mean()),
                "empirical_freq": float(y_arr[mask].mean()),
                "count": count,
            }
        )
    return pd.DataFrame(
        rows, columns=["bin_lower", "bin_upper", "mean_predicted", "empirical_freq", "count"]
    )


def expected_calibration_error(p: FloatArray, y: FloatArray, bins: int = 15) -> float:
    """Weighted mean absolute gap between confidence and accuracy, per bin."""
    curve = reliability_curve(p, y, bins=bins)
    if curve.empty:
        return 0.0
    n = curve["count"].sum()
    gap = (curve["mean_predicted"] - curve["empirical_freq"]).abs()
    return float((gap * curve["count"]).sum() / n)


def threshold_sweep(
    p: FloatArray,
    y: FloatArray,
    metric: Callable[[FloatArray, FloatArray], float],
    thresholds: FloatArray | None = None,
) -> pd.DataFrame:
    """`metric(y, p >= t)` for every threshold `t` — the full curve, not the argmax.

    `thresholds` defaults to 99 evenly spaced cut points in `(0, 1)`.
    """
    p_arr, y_arr = np.asarray(p, dtype=float), np.asarray(y)
    ts = (
        np.asarray(thresholds, dtype=float)
        if thresholds is not None
        else np.linspace(0.01, 0.99, 99)
    )
    rows = [{"threshold": float(t), "metric": metric(y_arr, (p_arr >= t).astype(int))} for t in ts]
    return pd.DataFrame(rows, columns=["threshold", "metric"])
