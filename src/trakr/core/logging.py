from __future__ import annotations

import logging
import os

from rich.logging import RichHandler

from trakr.cli.output import console

_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "warn": logging.WARNING,
    "error": logging.ERROR,
}


def configure_logging(verbose: bool = False, quiet: bool = False) -> None:
    """Configure root logger with a RichHandler.

    Priority: quiet > verbose > TRAKR_LOG_LEVEL env var > INFO default.
    """
    if quiet:
        level = logging.WARNING
    elif verbose:
        level = logging.DEBUG
    else:
        env = os.environ.get("TRAKR_LOG_LEVEL", "").lower()
        level = _LEVELS.get(env, logging.INFO)

    handler = RichHandler(
        console=console,
        show_path=False,
        show_time=False,
        markup=False,
        rich_tracebacks=True,
    )
    handler.setFormatter(logging.Formatter("%(message)s"))

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
