"""OpenRouter (OpenAI-compatible) chat loop with tool calling."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from vm_harness.docker_vm import VmHandle, ensure_vm
from vm_harness.tools import SYSTEM_PROMPT, TOOL_DEFINITIONS, dispatch_tool

logger = logging.getLogger(__name__)


def _openrouter_base() -> str:
    return (os.environ.get("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1").rstrip("/")


def _api_key() -> str:
    for key in ("OPENROUTER_API_KEY", "OPENAI_API_KEY"):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    raise RuntimeError("Set OPENROUTER_API_KEY (or OPENAI_API_KEY) in the environment")


def run_agent(
    task: str,
    *,
    model: str,
    agent_id: str,
    max_turns: int = 40,
    image: str | None = None,
) -> str:
    vm = ensure_vm(agent_id, image=image)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    headers = {
        "Authorization": f"Bearer {_api_key()}",
        "HTTP-Referer": os.environ.get("VM_HARNESS_HTTP_REFERER", "https://github.com/StefanPopa2001/hermes-agent"),
        "X-Title": os.environ.get("VM_HARNESS_APP_TITLE", "vm-harness"),
    }

    with httpx.Client(base_url=_openrouter_base(), timeout=httpx.Timeout(300.0)) as client:
        for turn in range(max_turns):
            body: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "tools": TOOL_DEFINITIONS,
                "tool_choice": "auto",
            }
            resp = client.post("/chat/completions", headers=headers, json=body)
            if resp.status_code == 429:
                import time

                time.sleep(3)
                resp = client.post("/chat/completions", headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []

            if not tool_calls:
                text = (choice.get("content") or "").strip()
                if not text:
                    text = str(choice.get("reasoning") or choice.get("reasoning_content") or "").strip()
                logger.info("done after %s turns (agent %s)", turn + 1, vm.agent_id)
                return text

            messages.append(
                {
                    "role": "assistant",
                    "content": choice.get("content"),
                    "tool_calls": tool_calls,
                }
            )

            for call in tool_calls:
                fn = call.get("function") or {}
                name = fn.get("name", "")
                raw_args = fn.get("arguments") or "{}"
                logger.info("tool %s", name)
                try:
                    result = dispatch_tool(vm, name, raw_args)
                except Exception as exc:  # noqa: BLE001 — surface to model
                    result = json.dumps({"error": str(exc)})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id"),
                        "name": name,
                        "content": result,
                    }
                )
                _maybe_inject_screenshot(vm, name, result, messages)

    return f"Stopped after {max_turns} turns without a final answer."


def _maybe_inject_screenshot(
    vm: VmHandle,
    tool_name: str,
    result: str,
    messages: list[dict[str, Any]],
) -> None:
    """Optional: after browser_screenshot, attach PNG for vision-capable models (VM_HARNESS_INJECT_SCREENSHOTS=1)."""
    if tool_name != "browser_screenshot" or os.environ.get("VM_HARNESS_INJECT_SCREENSHOTS") != "1":
        return
    try:
        data = json.loads(result)
    except json.JSONDecodeError:
        return
    path = data.get("screenshot_path")
    if not path or data.get("error"):
        return
    from vm_harness.docker_vm import read_vm_file
    import base64

    png = read_vm_file(vm, str(path))
    b64 = base64.standard_b64encode(png).decode("ascii")
    messages.append(
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "Screenshot from the last browser_screenshot tool call. "
                        "Use it if you need pixel-level detail."
                    ),
                },
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ],
        }
    )