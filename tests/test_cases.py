"""Run the shared cases. test_parity.py runs the same file through the website's validator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mcp_config_validator.validate import RULES, check

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_case(case: dict) -> None:
    result = check(case["text"])
    found = [
        {"severity": f.severity.value, "code": f.code, "path": list(f.path)}
        for f in result.findings
    ]
    assert found == case["findings"]
    assert result.server_count == case["servers"]


def test_every_rule_has_a_case() -> None:
    assert {f["code"] for c in CASES for f in c["findings"]} == set(RULES)
