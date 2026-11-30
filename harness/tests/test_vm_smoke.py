"""VM smoke tests (no LLM)."""

from __future__ import annotations

import json
import uuid

import pytest

from vm_harness.docker_vm import destroy_vm, ensure_vm, exec_browser, exec_shell


@pytest.fixture()
def agent_id() -> str:
    aid = f"pytest-{uuid.uuid4().hex[:8]}"
    yield aid
    destroy_vm(aid)


def test_shell_echo(agent_id: str) -> None:
    vm = ensure_vm(agent_id)
    out = exec_shell(vm, "echo harness-ok")
    assert out["exit_code"] == 0
    assert "harness-ok" in out["stdout"]


def test_browser_example_domain(agent_id: str) -> None:
    vm = ensure_vm(agent_id)
    nav = exec_browser(vm, {"action": "navigate", "url": "https://example.com"})
    assert nav.get("title") == "Example Domain"
    snap = exec_browser(vm, {"action": "snapshot"})
    blob = json.dumps(snap)
    assert "Example" in blob or "example" in blob.lower()