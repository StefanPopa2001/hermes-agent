"""OpenRouter vision calls (free VL models) on PNG bytes from the VM."""

from __future__ import annotations

import base64
import os
from typing import Any

import httpx

from vm_harness.loop import _api_key, _openrouter_base


def describe_image(
    png_bytes: bytes,
    prompt: str,
    *,
    model: str | None = None,
) -> str:
    model = (model or os.environ.get("VM_HARNESS_VISION_MODEL") or "nvidia/nemotron-3.5-super-vl:free").strip()
    b64 = base64.standard_b64encode(png_bytes).decode("ascii")
    headers = {
        "Authorization": f"Bearer {_api_key()}",
        "HTTP-Referer": os.environ.get("VM_HARNESS_HTTP_REFERER", "https://github.com/StefanPopa2001/hermes-agent"),
        "X-Title": os.environ.get("VM_HARNESS_APP_TITLE", "vm-harness-tests"),
    }
    body: dict[str, Any] = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }
        ],
        "max_tokens": 256,
    }
    with httpx.Client(base_url=_openrouter_base(), timeout=httpx.Timeout(180.0)) as client:
        resp = client.post("/chat/completions", headers=headers, json=body)
        resp.raise_for_status()
        payload = resp.json()
        choice = payload["choices"][0]["message"]
        text = (choice.get("content") or "").strip()
        if not text:
            for part in choice.get("parts") or []:
                if isinstance(part, dict) and part.get("type") == "text":
                    text = (part.get("text") or "").strip()
                    break
        return text