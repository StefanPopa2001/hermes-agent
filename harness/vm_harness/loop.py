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
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []

            if not tool_calls:
                text = choice.get("content") or ""
                logger.info("done after %s turns (agent %s)", turn + 1, vm.agent_id)
                return text.strip()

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

    return f"Stopped after {max_turns} turns without a final answer."