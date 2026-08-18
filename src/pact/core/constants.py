"""Cross-cutting numeric/policy constants that aren't config — M01.

Config (`configs/`) holds values a researcher might reasonably sweep or
override per run. This file holds values that never change with the
experiment — currently just HTTP retry policy for CDSE clients (M03's STAC
search/download, and M04's orbit-file lookup as of T-027).
"""

from __future__ import annotations

from urllib3.util.retry import Retry

# CDSE's STAC API rate-limits per IP (observed live, 2026-08-18: a wide-window
# search returned HTTP 429 "WAF: Rate limit exceeded" on the second page).
# No documented quota is published, so this is a general-purpose HTTP retry
# policy, not a number sourced from CDSE docs: 5 attempts, exponential
# backoff, retry on 429/5xx, and honour a `Retry-After` header if CDSE sends
# one. Live-verified this session to recover a real 429 within seconds.
STAC_RETRY_POLICY = Retry(
    total=5,
    backoff_factor=1.0,
    status_forcelist=(429, 500, 502, 503, 504),
    respect_retry_after_header=True,
    allowed_methods=frozenset({"GET", "POST"}),
)
