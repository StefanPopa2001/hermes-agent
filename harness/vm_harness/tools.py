"""OpenAI-style tool schemas and dispatch into the VM."""

from __future__ import annotations

import json
from typing import Any, Callable

from vm_harness.docker_vm import VmHandle, exec_browser, exec_shell

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a bash command inside the agent's isolated VM. Use for file work, installs, and scripts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run"},
                    "timeout_seconds": {
                        "type": "integer",
                        "description": "Max seconds to wait (default 120)",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_navigate",
            "description": "Open a URL in the VM browser (headless Chromium).",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": "Click an element by CSS selector or accessibility role name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "CSS selector"},
                    "ref": {"type": "string", "description": "Accessibility role label (simple match)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_type",
            "description": "Type into an input identified by CSS selector.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "submit": {"type": "boolean", "description": "Press Enter after typing"},
                },
                "required": ["selector", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_snapshot",
            "description": "Accessibility tree of the current page (prefer over screenshots for text models).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_screenshot",
            "description": "PNG screenshot saved inside the VM workspace (for vision models).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

SYSTEM_PROMPT = """You are an autonomous agent. All shell and browser tools run in a dedicated virtual machine (Docker sandbox), not on the operator's host.

Prefer browser_snapshot over screenshots when you do not need pixels. Keep commands small and inspect output before destructive steps. When finished, reply with a clear summary and stop calling tools."""


def _truncate(text: str, limit: int = 32_000) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 24] + "\n… (output truncated)"


def dispatch_tool(vm: VmHandle, name: str, arguments: str | dict) -> str:
    args = json.loads(arguments) if isinstance(arguments, str) else dict(arguments or {})

    if name == "run_shell":
        timeout = int(args.get("timeout_seconds") or 120)
        out = exec_shell(vm, str(args.get("command") or ""), timeout_s=timeout)
        body = {
            "exit_code": out["exit_code"],
            "stdout": _truncate(str(out.get("stdout") or "")),
            "stderr": _truncate(str(out.get("stderr") or "")),
        }
        return json.dumps(body, ensure_ascii=False)

    browser_map: dict[str, tuple[str, Callable[[dict], dict]]] = {
        "browser_navigate": ("navigate", lambda a: {"action": "navigate", "url": a.get("url", "")}),
        "browser_click": (
            "click",
            lambda a: {"action": "click", "selector": a.get("selector", ""), "ref": a.get("ref", "")},
        ),
        "browser_type": (
            "type",
            lambda a: {
                "action": "type",
                "selector": a.get("selector", ""),
                "text": a.get("text", ""),
                "submit": a.get("submit", False),
            },
        ),
        "browser_snapshot": ("snapshot", lambda _: {"action": "snapshot"}),
        "browser_screenshot": ("screenshot", lambda _: {"action": "screenshot"}),
    }
    if name in browser_map:
        payload = browser_map[name][1](args)
        result = exec_browser(vm, payload)
        return json.dumps(result, ensure_ascii=False)

    return json.dumps({"error": f"unknown tool {name}"})