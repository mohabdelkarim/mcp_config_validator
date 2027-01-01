"""Exit codes and output of the command line tool, run as a real process."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from mcp_config_validator import __version__
from mcp_config_validator.validate import format_report, validate

SRC = str(Path(__file__).parents[1] / "src")
LOCAL_HTTP = '{"mcpServers": {"a": {"url": "http://localhost:3000/mcp"}}}'
REMOTE_HTTP = '{"mcpServers": {"a": {"url": "http://example.com/mcp"}}}'


def run(*args: str, stdin: bytes = b"", encoding: str = "utf-8") -> tuple[int, str, str]:
    done = subprocess.run(
        [sys.executable, "-m", "mcp_config_validator", *args],
        input=stdin,
        capture_output=True,
        env={"PYTHONPATH": SRC, "PYTHONIOENCODING": encoding, "SYSTEMROOT": "C:\\Windows"},
    )
    return done.returncode, done.stdout.decode(encoding), done.stderr.decode(encoding)


@pytest.mark.parametrize(
    ("text", "flags", "code", "status"),
    [
        (LOCAL_HTTP, [], 0, "OK"),
        (LOCAL_HTTP, ["--strict"], 0, "OK"),
        (REMOTE_HTTP, [], 0, "OK"),
        (REMOTE_HTTP, ["--strict"], 1, "FAIL"),
        ("{", [], 1, "FAIL"),
    ],
)
def test_status_matches_exit_code(text: str, flags: list[str], code: int, status: str) -> None:
    returncode, out, _ = run("-", *flags, stdin=text.encode())
    assert returncode == code
    assert out.splitlines()[-1].startswith(status)


def test_reads_a_file_with_byte_order_mark(tmp_path: Path) -> None:
    file = tmp_path / "mcp.json"
    file.write_text(LOCAL_HTTP, encoding="utf-8-sig")
    assert run(str(file))[0] == 0


def test_missing_file_has_no_traceback(tmp_path: Path) -> None:
    code, _, err = run(str(tmp_path / "missing.json"))
    assert code == 1
    assert err.startswith("ERROR could not read")


def test_wrong_encoding_has_no_traceback(tmp_path: Path) -> None:
    file = tmp_path / "mcp.json"
    file.write_text(LOCAL_HTTP, encoding="utf-16")
    code, _, err = run(str(file))
    assert code == 1
    assert "not UTF-8" in err
    assert "Traceback" not in err


def test_names_the_terminal_cannot_show() -> None:
    text = json.dumps({"mcpServers": {"δοκιμή": {}}}, ensure_ascii=False)
    code, out, err = run(stdin=text.encode(), encoding="ascii")
    assert code == 1
    assert "missing" not in err and "Traceback" not in err
    assert "must set" in out


def test_messages_do_not_repeat_values() -> None:
    secret = "sk-not-a-real-key"
    body = {"command": f"npx --key {secret}", "args": secret, "env": {"A": [secret]}, "headers": secret}
    _, out, _ = run(stdin=json.dumps({"mcpServers": {"a": body}}).encode())
    assert secret not in out


def test_report_without_a_count_does_not_invent_one() -> None:
    report = format_report(validate({"mcpServers": {"a": {"command": "node"}}}))
    assert report == "OK    0 error(s), 0 warning(s)"


def test_names_cannot_control_the_terminal() -> None:
    _, out, _ = run(stdin=b'{"mcpServers": {"a\\u001b[31m\\u009b31m\\u007f": {}}}')
    assert not any(ord(c) < 32 or 127 <= ord(c) < 160 for c in out.replace("\r", "").replace("\n", ""))


def test_version() -> None:
    code, out, _ = run("--version")
    assert code == 0
    assert out.split() == ["mcp_config_validator", __version__]
