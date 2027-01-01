"""Validation rules for Cursor mcp.json files.

docs/validator.js applies the same rules in the browser. tests/cases.json holds the
expected result for both, and tests/test_parity.py fails when they disagree.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Any


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARN"


_E, _W = Severity.ERROR, Severity.WARNING

RULES: dict[str, Severity] = {
    "invalid_json": _E,
    "root_type": _E,
    "missing_mcp_servers": _E,
    "mcp_servers_type": _E,
    "no_servers": _W,
    "duplicate_key": _E,
    "server_name": _E,
    "server_type": _E,
    "missing_transport": _E,
    "transport_conflict": _W,
    "command_type": _E,
    "empty_command": _E,
    "command_shell_string": _E,
    "command_ambiguous": _W,
    "args_type": _E,
    "args_item_type": _E,
    "url_type": _E,
    "url_format": _E,
    "url_http": _W,
    "headers_type": _E,
    "header_name": _E,
    "header_value_type": _E,
    "env_type": _E,
    "env_value_type": _E,
    "field_without_command": _W,
    "field_without_url": _W,
}

Path = tuple[str | int, ...]

# Parsers give up at different depths, so both validators stop at the same one.
MAX_DEPTH = 100


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str
    path: Path = ()


@dataclass(frozen=True)
class Result:
    findings: list[Finding]
    server_count: int


class _Object(dict):
    """A parsed JSON object that remembers the keys it saw more than once."""

    duplicates: list[str]


def _build_object(pairs: list[tuple[str, Any]]) -> _Object:
    obj = _Object()
    obj.duplicates = []
    for key, value in pairs:
        if key in obj and key not in obj.duplicates:
            obj.duplicates.append(key)
        obj[key] = value
    return obj


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not allowed in JSON")


def check(raw: str) -> Result:
    """Parse and validate JSON text."""
    try:
        config = json.loads(
            raw.removeprefix("\ufeff"),
            object_pairs_hook=_build_object,
            parse_constant=_reject_constant,
            parse_int=float,  # int() refuses very long numbers, which are valid JSON
        )
    except json.JSONDecodeError as exc:
        detail = f"{exc.msg} (line {exc.lineno}, column {exc.colno})"
    except RecursionError:
        detail = "nested too deeply"
    except ValueError as exc:
        detail = str(exc)
    else:
        if not _too_deep(config):
            findings = validate(config)
            if isinstance(config, dict):
                findings = [*_duplicates(config, ()), *findings]
            return Result(findings, count_servers(config))
        detail = "nested too deeply"
    return Result([_finding("invalid_json", (), f"invalid JSON: {detail}")], 0)


def parse_and_validate(raw: str) -> list[Finding]:
    """Parse JSON text then validate the resulting config."""
    return check(raw).findings


def validate(config: Any) -> list[Finding]:
    """Validate a parsed config.

    Duplicate names are gone once JSON is parsed, so only check() and
    parse_and_validate() can report them.
    """
    if not isinstance(config, dict):
        return [_finding("root_type", (), "the file must contain a JSON object")]

    if "mcpServers" not in config:
        message = 'missing required key "mcpServers"'
        return [_finding("missing_mcp_servers", (), message)]

    servers = config["mcpServers"]
    path: Path = ("mcpServers",)
    if not isinstance(servers, dict):
        message = f'"mcpServers" must be an object of named servers (got {_type_name(servers)})'
        return [_finding("mcp_servers_type", path, message)]

    findings: list[Finding] = []
    if not servers:
        findings.append(_finding("no_servers", path, '"mcpServers" is empty'))

    for name, server in servers.items():
        findings.extend(_validate_server(str(name), server))
    return findings


def count_servers(config: Any) -> int:
    """Return number of entries under mcpServers when present."""
    if isinstance(config, dict) and isinstance(config.get("mcpServers"), dict):
        return len(config["mcpServers"])
    return 0


def format_report(
    findings: list[Finding], server_count: int | None = None, *, strict: bool = False
) -> str:
    """Render findings as a human-readable report."""
    lines = [f"{f.severity.value:<5} {f.message}" for f in findings]
    errors = sum(f.severity is Severity.ERROR for f in findings)
    warnings = len(findings) - errors
    failed = errors > 0 or (strict and warnings > 0)
    summary = f"{errors} error(s), {warnings} warning(s)"
    if server_count is not None:
        summary = f"{server_count} server(s) checked, {summary}"
    if strict and warnings and not errors:
        summary += " (--strict: warnings count as failures)"
    lines.append(f"{'FAIL' if failed else 'OK':<5} {summary}")
    return "\n".join(lines)


def _finding(code: str, path: Path, message: str) -> Finding:
    return Finding(RULES[code], code, message, path)


# Names come from the file, so they must not be able to move the cursor, change
# colors or reverse the text in a terminal. JSON already escapes the older codes.
_CONTROL = re.compile("[\x7f-\x9f\u2028-\u202e\u2066-\u2069]")


def _quote(text: str) -> str:
    return _CONTROL.sub(lambda m: f"\\u{ord(m[0]):04x}", json.dumps(text, ensure_ascii=False))


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    return "object"


def _describe(path: Path) -> str:
    """Name a place in the file: ("mcpServers", "a", "env", "B") -> server "a": "env.B"."""
    if path[0] == "mcpServers" and len(path) > 1:
        server = f"server {_quote(str(path[1]))}"
        return f"{server}: {_quote(_join(path[2:]))}" if len(path) > 2 else server
    return _quote(_join(path))


def _join(path: Path) -> str:
    text = ""
    for part in path:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else part
    return text


def _too_deep(config: Any) -> bool:
    """Tell whether objects and lists sit inside each other more than MAX_DEPTH times."""
    level = [config] if isinstance(config, (dict, list)) else []
    for _ in range(MAX_DEPTH):
        level = [
            child
            for parent in level
            for child in (parent.values() if isinstance(parent, dict) else parent)
            if isinstance(child, (dict, list))
        ]
        if not level:
            return False
    return True


def _duplicates(value: Any, path: Path) -> Iterator[Finding]:
    if isinstance(value, dict):
        for key in getattr(value, "duplicates", ()):
            where = (*path, key)
            message = f"{_describe(where)} is defined more than once; only the last one is used"
            yield _finding("duplicate_key", where, message)
        for key, child in value.items():
            yield from _duplicates(child, (*path, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _duplicates(child, (*path, index))


# str.strip() and \s cover different characters in Python and JavaScript, so both
# validators spell out the same set.
_SPACE = " \t\r\n\f\v\u00a0"


def _validate_server(name: str, server: Any) -> list[Finding]:
    findings: list[Finding] = []

    def add(code: str, problem: str, *field: str | int) -> None:
        path = ("mcpServers", name, *field)
        separator = " " if field else ": "
        findings.append(_finding(code, path, f"{_describe(path)}{separator}{problem}"))

    if not name.strip(_SPACE):
        add("server_name", "the name must not be blank")
    if not isinstance(server, dict):
        add("server_type", f"must be an object (got {_type_name(server)})")
        return findings

    has_command = "command" in server
    has_url = "url" in server
    if not has_command and not has_url:
        add("missing_transport", 'must set "command" or "url"')
    if has_command and has_url:
        add("transport_conflict", 'sets both "command" and "url"; keep only one')

    if has_command:
        command = server["command"]
        if not isinstance(command, str):
            add("command_type", f"must be a string (got {_type_name(command)})", "command")
        elif not command.strip(_SPACE):
            add("empty_command", "must not be blank", "command")
        else:
            code = _command_problem(command)
            if code == "command_shell_string":
                add(
                    code,
                    "holds a whole command line; keep the program in "
                    '"command" and move the rest to "args"',
                    "command",
                )
            elif code == "command_ambiguous":
                add(
                    code,
                    "contains a space; if part of it is an argument, "
                    'move that part to "args"',
                    "command",
                )

    if "args" in server:
        args = server["args"]
        if has_url and not has_command:
            add("field_without_command", 'only works together with "command"', "args")
        if not isinstance(args, list):
            add("args_type", f"must be a list of strings (got {_type_name(args)})", "args")
        else:
            for index, item in enumerate(args):
                if not isinstance(item, str):
                    message = f"must be a string (got {_type_name(item)})"
                    add("args_item_type", message, "args", index)

    if has_url:
        url = server["url"]
        if not isinstance(url, str):
            add("url_type", f"must be a string (got {_type_name(url)})", "url")
        else:
            code = _url_problem(url)
            if code == "url_format":
                message = "must be a full address, such as https://example.com/mcp"
                add(code, message, "url")
            elif code == "url_http":
                add(code, "uses http, so traffic is not encrypted; use https", "url")

    if "headers" in server:
        headers = server["headers"]
        if has_command and not has_url:
            add("field_without_url", 'only works together with "url"', "headers")
        if not isinstance(headers, dict):
            add("headers_type", f"must be an object (got {_type_name(headers)})", "headers")
        else:
            for key, value in headers.items():
                if not str(key).strip(_SPACE):
                    add("header_name", "has a blank header name", "headers", key)
                if not isinstance(value, str):
                    message = f"must be a string (got {_type_name(value)})"
                    add("header_value_type", message, "headers", key)

    if "env" in server:
        env = server["env"]
        if not isinstance(env, dict):
            add("env_type", f"must be an object (got {_type_name(env)})", "env")
        else:
            for key, value in env.items():
                if not isinstance(value, str):
                    message = f"must be a string (got {_type_name(value)})"
                    add("env_value_type", message, "env", key)

    if "envFile" in server and has_url and not has_command:
        add("field_without_command", 'only works together with "command"', "envFile")

    return findings


_HAS_SPACE = re.compile(r"[ \t\r\n\f\v\u00a0]")
_PATH_START = re.compile(r"(?:[A-Za-z]:[\\/]|[\\/]|\.{1,2}[\\/]|~[\\/]|\$\{)")
_FLAG = re.compile(r"[ \t\r\n\f\v\u00a0]--?[A-Za-z]")
_SECOND_PATH = re.compile(r"[ \t\r\n\f\v\u00a0](?:[A-Za-z]:[\\/]|[\\/]|\.{1,2}[\\/]|~[\\/])")
_PROGRAM_END = re.compile(r"\.(?:exe|cmd|bat|com)\Z", re.IGNORECASE)
_PROGRAM_THEN_MORE = re.compile(r"\.(?:exe|cmd|bat|com)[ \t\r\n\f\v\u00a0]", re.IGNORECASE)


def _command_problem(command: str) -> str | None:
    """Tell a command line ("npx -y pkg") from a path with spaces ("C:/Program Files/node.exe")."""
    text = command.strip(_SPACE)
    if not _HAS_SPACE.search(text):
        return None
    is_path = _PATH_START.match(text) is not None
    has_flag = _FLAG.search(text) is not None
    if _SECOND_PATH.search(text) or _PROGRAM_THEN_MORE.search(text):
        return "command_shell_string"
    if _PROGRAM_END.search(text) and (is_path or not has_flag):
        return None if is_path and not has_flag else "command_ambiguous"
    if has_flag:
        return "command_shell_string"
    if not is_path:
        return "command_shell_string"
    last_part = re.split(r"[\\/]", text)[-1]
    return "command_ambiguous" if _HAS_SPACE.search(last_part) else None


_VARIABLE = re.compile(r"\$\{[^}]*\}")
_URL = re.compile(r"(https?)://([^/?#]*)", re.IGNORECASE)
_URL_FORBIDDEN = re.compile(r"[\x00-\x20\x7f\u00a0]")
_HOST = re.compile(r"(\[[0-9A-Fa-f:.]+\]|[^:\[\]<>^|\\\"`{}%@]+)(?::([0-9]*))?")
_LOOPBACK = re.compile(
    r"(?:(?:.+\.)?localhost|127(?:\.[0-9]{1,3}){3}|\[::1\])", re.IGNORECASE
)


def _url_problem(url: str) -> str | None:
    if _URL_FORBIDDEN.search(_VARIABLE.sub("", url)):
        return "url_format"
    if url.startswith("${"):
        return None  # Cursor fills the variable in later, so there is nothing to check yet.
    match = _URL.match(_VARIABLE.sub("1", url))
    if not match:
        return "url_format"
    host_match = _HOST.fullmatch(match[2].rpartition("@")[2])
    if not host_match:
        return "url_format"
    host, port = host_match[1], host_match[2]
    if host.startswith(".") or ".." in host:
        return "url_format"
    if port and (len(port) > 5 or int(port) > 65535):
        return "url_format"
    original_host = _URL.match(url)
    host_is_variable = original_host is not None and "${" in original_host[2]
    if match[1].lower() == "http" and not host_is_variable and not _LOOPBACK.fullmatch(host):
        return "url_http"
    return None
