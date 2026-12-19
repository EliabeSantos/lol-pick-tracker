"""Command line entry point for the core process.

The core reads IPC requests from stdin and writes responses to stdout; all
diagnostics go to stderr.  This makes it a plain child process of the desktop
shell with no ports, sockets or HTTP servers involved.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from pick_tracker import __version__
from pick_tracker.config import CoreConfig, default_data_dir
from pick_tracker.ipc import IpcServer
from pick_tracker.ipc.handlers import build_dispatcher
from pick_tracker.logging_setup import configure_logging
from pick_tracker.services.core import Core

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pick-tracker-core",
        description="LoL Pick Tracker core: serves JSON IPC on stdin/stdout.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="data directory (default: platform data dir, override: PICK_TRACKER_DATA_DIR)",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="SQLAlchemy database URL (default: SQLite inside the data directory)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="diagnostic log level written to stderr",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    configure_logging(args.log_level)

    config = CoreConfig(
        data_dir=args.data_dir or default_data_dir(),
        db_url=args.db_url,
        log_level=args.log_level,
        app_version=__version__,
    )
    core = Core(config)
    dispatcher = build_dispatcher(core)
    server = IpcServer(dispatcher)
    try:
        return server.serve_forever()
    except KeyboardInterrupt:
        logger.info("interrupted")
        return 130
    finally:
        core.close()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
