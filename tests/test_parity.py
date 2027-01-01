"""The website and the command line must give the same answer for the same file."""

from __future__ import annotations

import itertools
import json
import os
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from mcp_config_validator.validate import check

HERE = Path(__file__).parent
CASES = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
NODE = shutil.which("node")

if NODE is None and not os.environ.get("CI"):
    pytest.skip("Node.js is not installed", allow_module_level=True)


def website(texts: list[str]) -> list[dict]:
    done = subprocess.run(
        [str(NODE), str(HERE / "run_website_validator.js")],
        input=json.dumps(texts).encode(),
        capture_output=True,
        check=True,
    )
    return json.loads(done.stdout)


def command_line(text: str) -> dict:
    result = check(text)
    return {
        "servers": result.server_count,
        "findings": [
            {"severity": f.severity.value, "code": f.code, "path": list(f.path), "message": f.message}
            for f in result.findings
        ],
    }


def assert_same(texts: list[str]) -> None:
    for text, theirs in zip(texts, website(texts), strict=True):
        ours = command_line(text)
        for result in (ours, theirs):
            for finding in result["findings"]:
                if finding["code"] == "invalid_json":
                    finding["message"] = ""  # each JSON parser words this its own way
        assert ours == theirs, text


def test_shared_cases() -> None:
    assert_same([case["text"] for case in CASES])


def test_every_combination_of_field_values() -> None:
    missing = object()
    options = {
        "command": [missing, None, "", "node", "npx -y pkg", 1],
        "url": [missing, None, "https://", "https://example.com", "http://example.com", 1],
        "args": [missing, None, [], ["a"], "a", [1]],
        "env": [missing, None, {"A": "1"}, {"A": 1}],
    }
    texts = []
    for values in itertools.product(*options.values()):
        server = {k: v for k, v in zip(options, values, strict=True) if v is not missing}
        texts.append(json.dumps({"mcpServers": {"demo": server}}))
    assert len(texts) == 864
    assert_same(texts)


def test_damaged_files() -> None:
    """Random edits to valid files: both parsers must accept and reject the same ones."""
    rng = random.Random(20270101)
    sources = [case["text"] for case in CASES if len(case["text"]) < 1000]
    alphabet = '{}[]",:\\/ \n\t\x00-+.0e19tfnu\u00a0\u2028\x85é'
    texts = []
    for _ in range(5000):
        chars = list(rng.choice(sources))
        for _ in range(rng.randint(1, 3)):
            at = rng.randint(0, len(chars))
            chars[at : at + rng.randint(0, 2)] = rng.choices(alphabet, k=rng.randint(0, 2))
        texts.append("".join(chars))
    assert_same(texts)
