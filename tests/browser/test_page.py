"""Use the website in a real browser. Needs: pip install -e ".[browser]" and playwright install chromium"""

from __future__ import annotations

import functools
import json
import os
import re
import threading
from collections.abc import Iterator
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import Browser, Page, expect, sync_playwright  # noqa: E402

from mcp_config_validator.validate import RULES  # noqa: E402

ROOT = Path(__file__).parents[2]
VALID = '{"mcpServers": {"demo": {"command": "node", "args": ["a.js"]}}}'
BROKEN = '{\n  "mcpServers": {\n    "demo": {\n      "command": "node",\n      "args": "a.js"\n    }\n  }\n}'
WIDTHS = [320, 360, 375, 390, 768, 1280, 1440]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture(scope="module")
def site() -> Iterator[str]:
    handler = functools.partial(QuietHandler, directory=str(ROOT / "docs"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = getattr(playwright, os.environ.get("BROWSER_NAME", "chromium")).launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser: Browser, site: str) -> Iterator[Page]:
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    problems: list[str] = []
    page.on("console", lambda m: problems.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("requestfailed", lambda r: problems.append(r.url))
    page.goto(site)
    page.evaluate("document.fonts.ready")
    yield page
    page.close()
    assert problems == []


def check(page: Page, text: str) -> None:
    page.locator("#config").fill(text)
    page.get_by_role("button", name="Check file").click()


def test_opens_with_a_checked_example(page: Page) -> None:
    expect(page.locator("#status")).to_have_text("Example file: 2 errors and 1 warning in 2 servers")
    expect(page.locator(".note")).to_have_count(3)


def test_note_sits_beside_its_line(page: Page) -> None:
    check(page, BROKEN)
    note = page.locator(".note").bounding_box()
    band = page.locator(".band").bounding_box()
    text = page.locator("#config").bounding_box()
    assert note and band and text
    assert abs(note["y"] - band["y"]) <= 2
    assert abs(band["y"] - (text["y"] + 12 + 4 * 26)) <= 1  # the fifth line
    expect(page.locator(".note")).to_contain_text('"args": ["a.js"]')


def test_old_result_disappears_when_the_text_changes(page: Page) -> None:
    check(page, VALID)
    expect(page.locator("#status")).to_have_text("No problems found in 1 server")
    # Read the status in the same step as the edit, before the automatic new check.
    status = page.evaluate("""() => {
        const config = document.getElementById("config");
        const status = document.getElementById("status");
        config.value = "{";
        config.dispatchEvent(new Event("input"));
        return [status.textContent, status.dataset.state];
    }""")
    assert status == ["Changed since the last check", ""]
    expect(page.locator("#status")).to_have_text("The file can’t be read yet: 1 error")


def test_replaced_text_can_be_restored(page: Page) -> None:
    check(page, BROKEN)
    for button in ("Example", "Clear", "Format"):
        page.get_by_role("button", name=button, exact=True).click()
        assert page.locator("#config").input_value() != BROKEN or button == "Format"
        if button != "Format":
            page.get_by_role("button", name="Undo").click()
        assert page.locator("#config").input_value() == BROKEN


def test_format_changes_only_whitespace(page: Page) -> None:
    source = '{"mcpServers":{"a":{"command":"x\\u0041 {,}","n":12345678901234567890.10,"e":{},"l":[ ],"args":["1","2"]}}}'
    page.locator("#config").fill(source)
    page.get_by_role("button", name="Format").click()
    formatted = page.locator("#config").input_value()
    assert json.loads(formatted) == json.loads(source)
    assert "\\u0041 {,}" in formatted and "12345678901234567890.10" in formatted
    assert len(formatted.splitlines()) == 14


def test_names_are_shown_as_text(page: Page) -> None:
    text = json.dumps({"mcpServers": {"<img src=x onerror=alert(1)>": {"command": "<b>x</b> -y", "args": "<i>"}}})
    check(page, text)
    expect(page.locator(".note")).to_have_count(2)
    assert page.locator(".note img, .note b, .note i").count() == 0


def test_works_with_the_keyboard_only(page: Page) -> None:
    page.locator("#config").focus()
    page.keyboard.press("Control+a")
    page.keyboard.insert_text(BROKEN)
    page.keyboard.press("Control+Enter")
    expect(page.locator(".note")).to_have_count(1)
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Error on line 5")).to_be_focused()
    page.keyboard.press("Enter")
    selected = page.evaluate("(() => { const c = document.getElementById('config'); return c.value.slice(c.selectionStart, c.selectionEnd); })()")
    assert selected.strip() == '"args": "a.js"'


def test_many_problems_start_shortened(page: Page) -> None:
    check(page, json.dumps({"mcpServers": {f"s{i}": {} for i in range(300)}}, indent=2))
    expect(page.locator(".note")).to_have_count(50)
    page.get_by_role("button", name="Show 250 more problems").click()
    expect(page.locator(".note")).to_have_count(300)


def test_typing_in_a_long_file_keeps_the_scroll_position(page: Page) -> None:
    page.locator("#config").fill("\n".join(["{"] * 400))
    page.evaluate("window.scrollTo(0, 5000)")
    page.evaluate("document.getElementById('config').dispatchEvent(new Event('input'))")
    assert page.evaluate("window.scrollY") == 5000


@pytest.mark.parametrize("width", WIDTHS)
def test_page_never_scrolls_sideways(page: Page, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 800})
    page.reload()
    long_name = "n" * 120
    for text in (None, VALID, "{", json.dumps({"mcpServers": {long_name: {"command": f"npx --{long_name}"}}}, indent=2)):
        if text is not None:
            if page.get_by_role("button", name="Edit file").count():
                page.get_by_role("button", name="Edit file").click()
            check(page, text)
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0


def test_narrow_screen_puts_the_note_under_its_line(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 800})
    page.reload()
    page.get_by_role("button", name="Edit file").click()
    check(page, BROKEN)
    follows = page.locator(".review .row").nth(4).evaluate("row => row.nextElementSibling.className")
    assert follows == "note error"
    page.get_by_role("button", name="Error on line 5").click()
    expect(page.locator("#config")).to_be_focused()


def test_nothing_is_sent_or_stored(page: Page, site: str) -> None:
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url))
    check(page, BROKEN)
    page.wait_for_timeout(300)
    assert requests == []
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert page.evaluate("performance.getEntriesByType('resource').every(r => r.name.startsWith(location.origin))")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_text_contrast(page: Page, scheme: str) -> None:
    page.emulate_media(color_scheme=scheme)
    names = ["page", "ink", "soft", "file", "edge", "error", "error-band", "warn", "warn-band", "ok"]
    colors = page.evaluate(
        "names => Object.fromEntries(names.map(n => [n, getComputedStyle(document.documentElement).getPropertyValue('--' + n).trim()]))",
        names,
    )

    def light(name: str) -> float:
        parts = [int(colors[name][i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def contrast(a: str, b: str) -> float:
        high, low = sorted((light(a), light(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for front, back in (
        ("ink", "page"), ("ink", "file"), ("ink", "error-band"), ("ink", "warn-band"),
        ("soft", "page"), ("soft", "file"), ("soft", "error-band"), ("soft", "warn-band"),
        ("error", "page"), ("warn", "page"), ("ok", "page"),
    ):
        assert contrast(front, back) >= 4.5, (front, back)
    assert contrast("edge", "page") >= 3


def test_every_rule_is_explained(page: Page) -> None:
    listed = page.locator("#rules tbody tr").evaluate_all(
        "rows => rows.map(r => [r.cells[0].textContent, r.cells[2].textContent])"
    )
    words = {"ERROR": "Error", "WARN": "Warning"}
    assert listed == [[code, words[severity.value]] for code, severity in RULES.items()]
    help_text = (ROOT / "docs" / "app.js").read_text(encoding="utf-8")
    explained = re.findall(r"^    (\w+): \[", help_text, re.MULTILINE)
    assert sorted(explained) == sorted(RULES)


@pytest.mark.parametrize("width", [320, 768])
def test_narrow_layout_does_not_wait_for_the_script(browser: Browser, site: str, width: int) -> None:
    page = browser.new_page(viewport={"width": width, "height": 800}, java_script_enabled=False)
    page.goto(site)
    sheet = page.locator(".sheet").bounding_box()
    file = page.locator(".file").bounding_box()
    page.close()
    assert sheet and file
    assert sheet["x"] + sheet["width"] <= width
    assert file["width"] == sheet["width"]


def test_long_lines_do_not_cover_the_line_numbers(page: Page) -> None:
    check(page, json.dumps({"mcpServers": {"a": {"command": "node", "args": ["x" * 400]}}}))
    config = page.locator("#config")
    config.evaluate("config => { config.scrollLeft = 300; }")
    text, numbers = config.bounding_box(), page.locator("#numbers").bounding_box()
    assert config.evaluate("config => config.scrollLeft") == 300
    assert text and numbers
    assert text["x"] >= numbers["x"] + numbers["width"]


def test_redraws_when_the_window_becomes_narrow(page: Page) -> None:
    page.set_viewport_size({"width": 390, "height": 800})
    expect(page.locator(".review .note")).to_have_count(3)
    page.set_viewport_size({"width": 1280, "height": 800})
    expect(page.locator("#notes .note")).to_have_count(3)
    expect(page.locator("#config")).to_be_visible()
