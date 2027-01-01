"""Validate Cursor MCP JSON configs."""

from __future__ import annotations

__version__ = "0.2.0"

from mcp_config_validator.validate import (
    RULES,
    Finding,
    Result,
    Severity,
    check,
    format_report,
    parse_and_validate,
    validate,
)

__all__ = [
    "RULES",
    "Finding",
    "Result",
    "Severity",
    "check",
    "format_report",
    "parse_and_validate",
    "validate",
    "__version__",
]
