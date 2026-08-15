"""Structured logging tagged with a per-process run id — M01, `07-CONVENTIONS.md` §8.

`get_logger` is the only entry point into logging anywhere in `src/` —
`print` is never used. Every record emitted through a logger returned here
carries a `run_id` attribute, so log lines from the same process can be
correlated (e.g. by a formatter using `%(run_id)s`) without threading a run
id through every function call.
"""

from __future__ import annotations

import logging
import uuid

_RUN_ID = uuid.uuid4().hex[:8]


class _RunIdFilter(logging.Filter):
    """Stamps every record passing through with this process's run id."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = _RUN_ID
        return True


def get_logger(name: str) -> logging.Logger:
    """Return a logger whose records are stamped with this process's run id.

    Args:
        name: Logger name, conventionally `__name__` of the calling module.

    Returns:
        A standard `logging.Logger`. Handler/formatter configuration is left
        to the entry point (script or test runner); this only guarantees
        `record.run_id` is set.
    """
    logger = logging.getLogger(name)
    if not any(isinstance(f, _RunIdFilter) for f in logger.filters):
        logger.addFilter(_RunIdFilter())
    return logger
