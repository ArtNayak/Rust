"""Metrics — M15, T-061.

Every metric PACT/B1-B6 report goes through here. `balanced_accuracy` is the
PRIMARY metric (ADR-0020) — bare accuracy is never computed as a headline
number and is deliberately absent from this module. Only names in
`METRIC_REGISTRY` may be requested; `get_metric` raises on anything else
(ADR-0020: "requesting anything else raises").

`y`/`yhat` throughout are severity classes, ints in `0..K-1` (K=5: none,
mild, moderate, severe, very severe). `pr_auc`/`roc_auc` are the two
exceptions: `02-MODULES.md` leaves their args as `(...)`, and C-12
(`Predictions`) defines exactly one binary score column, `p_binary =
p_ge_3` — so they take `(y, p_binary)` and binarize `y` at severity >= 3
internally, matching the one binary operating point the data contract
actually defines.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeAlias

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    roc_auc_score,
)

from pact.core.exceptions import PactError

IntArray: TypeAlias = "Sequence[int] | np.ndarray"


def balanced_accuracy(y: IntArray, yhat: IntArray) -> float:
    """Mean per-class recall. PRIMARY metric (ADR-0020).

    A class entirely absent from `y` contributes no term (sklearn averages
    recall only over classes present in `y_true`) — it does not raise and
    does not silently count as perfect or zero.
    """
    return float(balanced_accuracy_score(y, yhat))


def macro_f1(y: IntArray, yhat: IntArray) -> float:
    """Unweighted mean of per-class F1, over classes present in `y` or `yhat`."""
    return float(f1_score(y, yhat, average="macro", zero_division=0))


def mcc(y: IntArray, yhat: IntArray) -> float:
    """Multiclass Matthews correlation coefficient, in [-1, 1]."""
    return float(matthews_corrcoef(y, yhat))


def pr_auc(y: IntArray, p_binary: Sequence[float] | np.ndarray) -> float:
    """PR-AUC (average precision) at the binary severity>=3 operating point."""
    y_bin = np.asarray(y) >= 3
    return float(average_precision_score(y_bin, p_binary))


def roc_auc(y: IntArray, p_binary: Sequence[float] | np.ndarray) -> float:
    """ROC-AUC at the binary severity>=3 operating point."""
    y_bin = np.asarray(y) >= 3
    return float(roc_auc_score(y_bin, p_binary))


def per_severity_recall(y: IntArray, yhat: IntArray, K: int = 5) -> dict[int, float]:
    """Recall per severity class 0..K-1.

    A class with zero true instances has undefined recall — reported as
    `float("nan")`, never silently 0 or 1 (that would misrepresent a class
    this fold never saw as either a total miss or a perfect score).
    """
    y_arr, yhat_arr = np.asarray(y), np.asarray(yhat)
    recall: dict[int, float] = {}
    for k in range(K):
        support = y_arr == k
        n = int(support.sum())
        recall[k] = float((yhat_arr[support] == k).sum() / n) if n > 0 else float("nan")
    return recall


def confusion(y: IntArray, yhat: IntArray, K: int) -> np.ndarray:
    """K x K confusion matrix, rows=true, cols=predicted, fixed shape regardless
    of which classes actually appear in `y`/`yhat`."""
    return confusion_matrix(y, yhat, labels=list(range(K)))


def generalization_gap(r1: float, r4: float) -> float:
    """R1 (i.i.d.) minus R4 (spatiotemporal blocked) balanced accuracy.

    A headline number in its own right (ADR-0020), not just a diagnostic —
    a large gap means the model exploited a shortcut R4 doesn't provide.
    """
    return r1 - r4


METRIC_REGISTRY: dict[str, Callable[..., object]] = {
    "balanced_accuracy": balanced_accuracy,
    "macro_f1": macro_f1,
    "mcc": mcc,
    "pr_auc": pr_auc,
    "roc_auc": roc_auc,
    "per_severity_recall": per_severity_recall,
    "confusion": confusion,
    "generalization_gap": generalization_gap,
}


def get_metric(name: str) -> Callable[..., object]:
    """Look up a metric by its `METRIC_REGISTRY` name.

    Raises:
        PactError: `name` is not a registered metric (ADR-0020: only the
            pre-registered set may be reported).
    """
    try:
        return METRIC_REGISTRY[name]
    except KeyError:
        raise PactError(
            f"'{name}' is not a registered metric",
            stage="evaluation.metrics",
            reason_code="unregistered_metric",
        ) from None
