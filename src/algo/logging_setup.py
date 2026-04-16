"""Structured logging setup. JSON for production, pretty console for local dev."""
from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from algo.config import get_settings

_configured = False


def configure_logging(force: bool = False) -> None:
    """Configure structlog + stdlib logging once per process."""
    global _configured
    if _configured and not force:
        return

    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=level,
        stream=sys.stdout,
        format="%(message)s",
        force=True,
    )

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_format == "json":
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str | None = None, **context: Any) -> Any:
    """Return a bound structlog logger, configuring if needed.

    Typed as ``Any`` because structlog's runtime-proxied logger doesn't
    round-trip through mypy cleanly; this keeps call sites ergonomic.
    """
    configure_logging()
    logger = structlog.get_logger(name)
    if context:
        logger = logger.bind(**context)
    return logger
