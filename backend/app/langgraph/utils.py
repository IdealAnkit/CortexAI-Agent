import logging
from time import perf_counter
from typing import Any

logger = logging.getLogger(__name__)


def node_started(name: str) -> float:
    logger.info("%s started", name)
    return perf_counter()


def node_completed(name: str, started_at: float, **details: Any) -> None:
    elapsed_ms = (perf_counter() - started_at) * 1000
    logger.info("%s completed duration_ms=%.1f %s", name, elapsed_ms, details)
