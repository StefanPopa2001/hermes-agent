"""CLI entry: vm-harness run | list | destroy."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path  # used by test subcommand

from vm_harness.docker_vm import destroy_vm, ensure_vm, list_agents, normalize_agent_id
from vm_harness.loop import run_agent


def _load_dotenv() -> None:
    for path in (
        Path.home() / ".hermes" / ".env",
        Path.cwd() / ".env",
    ):
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip("'\"")
            if key and key not in __import__("os").environ:
                __import__("os").environ[key] = val


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    _load_dotenv()

    parser = argparse.ArgumentParser(
        prog="vm-harness",
        description="Run tool-calling agents with an isolated Docker VM (shell + Playwright).",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="Run a task with an OpenRouter model")
    run_p.add_argument("task", help="What the agent should accomplish")
    run_p.add_argument("-m", "--model", default="anthropic/claude-sonnet-4", help="OpenRouter model id")
    run_p.add_argument("-a", "--agent-id", default="", help="Stable VM identity (default: random)")
    run_p.add_argument("--max-turns", type=int, default=40)
    run_p.add_argument("--image", default="", help="Override VM_HARNESS_IMAGE docker image")

    sub.add_parser("list", help="List VM harness containers")

    destroy_p = sub.add_parser("destroy", help="Remove a VM container")
    destroy_p.add_argument("agent_id")

    sub.add_parser("test", help="Run integration tests (free OpenRouter vision models)")

    ensure_p = sub.add_parser("ensure", help="Start VM without running a task")
    ensure_p.add_argument("agent_id", nargs="?", default="")
    ensure_p.add_argument("--image", default="")

    args = parser.parse_args(argv)

    if args.cmd == "list":
        rows = list_agents()
        if not rows:
            print("No vm-harness containers.")
            return 0
        for row in rows:
            print(f"{row['agent_id']}\t{row['status']}\t{row['image']}\t{row['id']}")
        return 0

    if args.cmd == "destroy":
        ok = destroy_vm(args.agent_id)
        print("removed" if ok else "not found")
        return 0

    if args.cmd == "test":
        import pytest

        raise SystemExit(pytest.main([str(Path(__file__).resolve().parent.parent / "tests"), "-v", "--tb=short"]))

    if args.cmd == "ensure":
        aid = normalize_agent_id(args.agent_id)
        vm = ensure_vm(aid, image=args.image or None)
        print(f"{vm.agent_id}\t{vm.container_id}\t{vm.image}")
        return 0

    if args.cmd == "run":
        import os

        if not args.model and not os.environ.get("VM_HARNESS_DEFAULT_MODEL"):
            os.environ.setdefault(
                "VM_HARNESS_DEFAULT_MODEL", "particle-ai/particle-1:free"
            )
        default_model = os.environ.get("VM_HARNESS_DEFAULT_MODEL", "particle-ai/particle-1:free")
        aid = normalize_agent_id(args.agent_id) if args.agent_id else ""
        if not aid:
            import uuid

            aid = f"run-{uuid.uuid4().hex[:8]}"
        answer = run_agent(
            args.task,
            model=args.model or default_model,
            agent_id=aid,
            max_turns=args.max_turns,
            image=args.image or None,
        )
        print(answer)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())