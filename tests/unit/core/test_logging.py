"""Tests for pact.core.logging — get_logger (T-004)."""

import logging

from pact.core.logging import get_logger


def test_get_logger_stamps_run_id(caplog) -> None:
    logger = get_logger("pact.test_logging.a")
    with caplog.at_level(logging.INFO):
        logger.info("hello")
    assert caplog.records[0].run_id


def test_get_logger_same_run_id_across_loggers(caplog) -> None:
    """Regression guard: the run id must not be regenerated per get_logger call."""
    a = get_logger("pact.test_logging.b")
    b = get_logger("pact.test_logging.c")
    with caplog.at_level(logging.INFO):
        a.info("from a")
        b.info("from b")
    assert caplog.records[0].run_id == caplog.records[1].run_id


def test_get_logger_idempotent_filter() -> None:
    """Regression guard: repeated get_logger() calls don't stack duplicate filters."""
    get_logger("pact.test_logging.d")
    get_logger("pact.test_logging.d")
    logger = logging.getLogger("pact.test_logging.d")
    assert len(logger.filters) == 1
