"""Runs inside the sandbox container (via docker exec). One JSON payload in, JSON result out."""

from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright

_WORKSPACE = Path(os.environ.get("HARNESS_WORKSPACE", "/workspace"))
PROFILE_DIR = _WORKSPACE / ".harness-browser-profile"
STATE_FILE = _WORKSPACE / "browser-state.json"


def _load_state() -> dict:
    if STATE_FILE.is_file():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def _save_state(**fields: str) -> None:
    data = _load_state()
    data.update({k: v for k, v in fields.items() if v})
    STATE_FILE.write_text(json.dumps(data), encoding="utf-8")


def _restore_page(page: Page) -> None:
    last = _load_state().get("last_url", "").strip()
    blank = page.url in ("about:blank", "") or page.url.startswith("chrome://")
    if last and blank:
        page.goto(last, wait_until="domcontentloaded", timeout=60_000)


@contextmanager
def _page():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE_DIR),
            headless=True,
            args=["--no-sandbox"] if Path("/.dockerenv").exists() else [],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        _restore_page(page)
        try:
            yield page
        finally:
            ctx.close()


def _a11y_snapshot(page: Page, *, max_chars: int = 24_000) -> str:
    tree = page.accessibility.snapshot(interesting_only=True)
    text = json.dumps(tree, indent=2, ensure_ascii=False)
    if len(text) > max_chars:
        text = text[: max_chars - 40] + "\n… (truncated)"
    return text


def run_action(payload: dict) -> dict:
    action = (payload.get("action") or "").strip()
    if not action:
        return {"error": "missing action"}

    try:
        with _page() as page:
            if action == "navigate":
                url = payload.get("url", "").strip()
                if not url:
                    return {"error": "url required"}
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                _save_state(last_url=page.url)
                return {"url": page.url, "title": page.title()}
            if action == "click":
                ref = payload.get("ref", "").strip()
                selector = payload.get("selector", "").strip()
                if selector:
                    page.locator(selector).click(timeout=30_000)
                elif ref:
                    page.get_by_text(ref, exact=False).first.click(timeout=30_000)
                else:
                    return {"error": "ref or selector required"}
                return {"url": page.url, "title": page.title()}
            if action == "type":
                selector = payload.get("selector", "").strip()
                text = payload.get("text", "")
                submit = bool(payload.get("submit"))
                if not selector:
                    return {"error": "selector required"}
                loc = page.locator(selector)
                loc.fill(text, timeout=30_000)
                if submit:
                    loc.press("Enter")
                return {"url": page.url, "title": page.title()}
            if action == "snapshot":
                return {
                    "url": page.url,
                    "title": page.title(),
                    "accessibility_tree": _a11y_snapshot(page),
                }
            if action == "screenshot":
                path = _WORKSPACE / "last-screenshot.png"
                page.screenshot(path=str(path), full_page=False)
                return {"url": page.url, "title": page.title(), "screenshot_path": str(path)}
            return {"error": f"unknown action {action!r}"}
    except PlaywrightError as exc:
        return {"error": str(exc)}


def main() -> None:
    raw = sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()
    payload = json.loads(raw)
    print(json.dumps(run_action(payload), ensure_ascii=False))


if __name__ == "__main__":
    main()