"""CLI entry point for mcp_config_validator."""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from typing import Sequence

from mcp_config_validator import __version__
from mcp_config_validator.validate import (
    Severity,
    check,
    format_report,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp_config_validator",
        description="Validate Cursor MCP JSON configs (mcpServers).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "path",
        nargs="?",
        help="Path to mcp.json (reads stdin when omitted or set to -)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on warnings too",
    )
    return parser


def _read(path: str | None) -> str:
    # utf-8-sig also accepts the byte order mark that some Windows editors add.
    if path and path != "-":
        return Path(path).read_bytes().decode("utf-8-sig")
    return sys.stdin.buffer.read().decode("utf-8-sig")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        # Names in the file may hold characters that the terminal cannot show.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")

    source = args.path if args.path and args.path != "-" else "stdin"
    try:
        raw = _read(args.path)
    except OSError as exc:
        print(f"ERROR could not read {source}: {exc.strerror or exc}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"ERROR {source} is not UTF-8 text; save it as UTF-8 and try again", file=sys.stderr)
        return 1

    result = check(raw)
    print(format_report(result.findings, result.server_count, strict=args.strict))
    has_error = any(f.severity is Severity.ERROR for f in result.findings)
    return int(has_error or (args.strict and bool(result.findings)))


if __name__ == "__main__":
    raise SystemExit(main())
