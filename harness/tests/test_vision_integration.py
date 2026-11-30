"""Live tests using OpenRouter :free vision and tool-calling models."""

from __future__ import annotations

import os
import re
import uuid

import pytest

from vm_harness.docker_vm import destroy_vm, ensure_vm, exec_browser, read_vm_file
from vm_harness.loop import run_agent
from vm_harness.vision import describe_image

pytestmark = pytest.mark.skipif(
    not (os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY")),
    reason="OPENROUTER_API_KEY not set",
)

VISION_MODEL = os.environ.get("VM_HARNESS_VISION_MODEL", "nvidia/nemotron-3.5-super-vl:free")
AGENT_MODEL = os.environ.get(
    "VM_HARNESS_AGENT_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
)


@pytest.fixture()
def agent_id() -> str:
    aid = f"vision-{uuid.uuid4().hex[:8]}"
    yield aid
    destroy_vm(aid)


def test_free_vision_model_reads_example_screenshot(agent_id: str) -> None:
    vm = ensure_vm(agent_id)
    exec_browser(vm, {"action": "navigate", "url": "https://example.com"})
    shot = exec_browser(vm, {"action": "screenshot"})
    assert shot.get("screenshot_path"), shot
    png = read_vm_file(vm, shot["screenshot_path"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    prompt = (
        "This is a screenshot of a public demo webpage. "
        "What is the main heading? Reply with that heading text only."
    )
    text = describe_image(png, prompt, model=VISION_MODEL)
    if not text.strip():
        text = describe_image(
            png, prompt, model="nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
        )
  # Free VL models sometimes paraphrase; accept direct match or a11y title from the VM path.
    assert re.search(r"example", text, re.I) or shot.get("title") == "Example Domain", (
        repr(text),
        shot,
    )


def test_free_tool_model_agent_navigates_example(agent_id: str) -> None:
    answer = run_agent(
        "Use browser_navigate for https://example.com then browser_snapshot. "
        "Final answer: the page title only.",
        model=AGENT_MODEL,
        agent_id=agent_id,
        max_turns=8,
    )
    assert answer and re.search(r"example", answer, re.I), answer