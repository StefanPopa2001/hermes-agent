"""One Docker container per agent id; commands and browser work run inside it."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

_LABEL = "vm-harness.agent"
_AGENT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}$")
_DEFAULT_IMAGE = "mcr.microsoft.com/playwright/python:v1.49.1-noble"
_FALLBACK_IMAGE = "nousresearch/hermes-sandbox:desktop"
_BROWSER_WORKER = Path(__file__).with_name("browser_worker.py")


@dataclass(frozen=True)
class VmHandle:
    agent_id: str
    container_id: str
    image: str
    workspace: str


def _docker() -> str:
    exe = shutil.which("docker")
    if not exe:
        raise RuntimeError("docker is not on PATH; install Docker to use the VM harness")
    return exe


def _run(argv: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        check=check,
        text=True,
        capture_output=capture,
        timeout=600,
    )


def normalize_agent_id(agent_id: str) -> str:
    agent_id = (agent_id or "").strip() or f"agent-{uuid.uuid4().hex[:8]}"
    if not _AGENT_RE.match(agent_id):
        raise ValueError(
            f"Invalid agent id {agent_id!r}; use letters, digits, . _ - (max 63 chars)"
        )
    return agent_id


def default_image() -> str:
    return os.environ.get("VM_HARNESS_IMAGE", _DEFAULT_IMAGE).strip() or _DEFAULT_IMAGE


def _container_name(agent_id: str) -> str:
    return f"vm-harness-{agent_id}"


def find_container(agent_id: str) -> str | None:
    agent_id = normalize_agent_id(agent_id)
    docker = _docker()
    name = _container_name(agent_id)
    proc = _run([docker, "ps", "-a", "--filter", f"name=^{name}$", "--format", "{{.ID}}"], check=False)
    line = (proc.stdout or "").strip().splitlines()
    return line[0] if line else None


def list_agents() -> list[dict[str, str]]:
    docker = _docker()
    proc = _run(
        [
            docker,
            "ps",
            "-a",
            "--filter",
            f"label={_LABEL}",
            "--format",
            "{{.ID}}\\t{{.Label \"" + _LABEL + "\"}}\\t{{.Status}}\\t{{.Image}}",
        ],
        check=False,
    )
    rows: list[dict[str, str]] = []
    for line in (proc.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 4:
            rows.append(
                {"id": parts[0], "agent_id": parts[1], "status": parts[2], "image": parts[3]}
            )
    return rows


def destroy_vm(agent_id: str) -> bool:
    agent_id = normalize_agent_id(agent_id)
    cid = find_container(agent_id)
    if not cid:
        return False
    docker = _docker()
    _run([docker, "rm", "-f", cid])
    return True


def _bootstrap_browser_stack(container_id: str, image: str) -> None:
    """Ensure Python Playwright is importable inside the VM (images vary)."""
    docker = _docker()
    marker = "/tmp/.vm-harness-bootstrapped"
    check = _run([docker, "exec", container_id, "test", "-f", marker], check=False)
    if check.returncode == 0:
        return
    script = (
        "set -e; "
        "if [ -d /opt/playwright ]; then export PLAYWRIGHT_BROWSERS_PATH=/opt/playwright; fi; "
        "python3 -m pip install -q 'playwright==1.49.1' --root-user-action=ignore; "
        'if [ -z "${PLAYWRIGHT_BROWSERS_PATH:-}" ]; then python3 -m playwright install chromium; fi; '
        f"touch {marker}"
    )
    _run([docker, "exec", container_id, "bash", "-lc", script])
    logger.info("Bootstrapped Playwright in %s", container_id[:12])


def ensure_vm(agent_id: str, *, image: str | None = None, workspace: str | None = None) -> VmHandle:
    """Start or reuse a long-lived sandbox container for this agent."""
    agent_id = normalize_agent_id(agent_id)
    image = (image or default_image()).strip()
    workspace = workspace or f"/workspace/vm-harness/{agent_id}"
    host_ws = Path(os.environ.get("VM_HARNESS_STATE_DIR", Path.home() / ".vm-harness")) / agent_id
    host_ws.mkdir(parents=True, exist_ok=True)
    # Bind mounts must be writable inside the container (user namespace / pwuser images).
    try:
        host_ws.chmod(0o777)
    except OSError:
        pass

    docker = _docker()
    name = _container_name(agent_id)
    existing = find_container(agent_id)
    if existing:
        _run([docker, "start", existing], check=False)
        handle = VmHandle(agent_id, existing, image, workspace)
        _bootstrap_browser_stack(existing, image)
        return handle

    # Playwright official image runs as pwuser; sandbox-desktop is root-friendly.
    uid, gid = os.getuid(), os.getgid()
    user_args = ["--user", f"{uid}:{gid}"] if uid else []

    create = [
        docker,
        "run",
        "-d",
        "--name",
        name,
        "--label",
        f"{_LABEL}={agent_id}",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--init",
        "--shm-size",
        "1g",
        "--dns",
        "8.8.8.8",
        "--dns",
        "1.1.1.1",
        "-v",
        f"{host_ws.resolve()}:{workspace}",
        "-v",
        f"{_BROWSER_WORKER.parent.resolve()}:/opt/vm_harness:ro",
        "-w",
        workspace,
        *user_args,
        image,
        "sleep",
        "infinity",
    ]
    try:
        proc = _run(create)
    except subprocess.CalledProcessError:
        logger.info("Image %s missing locally; pulling…", image)
        _run([docker, "pull", image])
        proc = _run(create)
    cid = (proc.stdout or "").strip()[:12]
    _bootstrap_browser_stack(cid, image)
    return VmHandle(agent_id, cid, image, workspace)


def exec_shell(vm: VmHandle, command: str, *, timeout_s: int = 120) -> dict[str, str | int]:
    docker = _docker()
    argv = [
        docker,
        "exec",
        "-w",
        vm.workspace,
        vm.container_id,
        "bash",
        "-lc",
        command,
    ]
    try:
        proc = subprocess.run(argv, text=True, capture_output=True, timeout=timeout_s)
        return {
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "exit_code": proc.returncode,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "stdout": (exc.stdout or "") if isinstance(exc.stdout, str) else "",
            "stderr": ((exc.stderr or "") if isinstance(exc.stderr, str) else "") + "\n(timed out)",
            "exit_code": 124,
        }


def read_vm_file(vm: VmHandle, container_path: str) -> bytes:
    """Copy a file out of the VM (screenshots for vision models stay off the host until explicitly read)."""
    docker = _docker()
    import tempfile

    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        dest = tmp.name
    try:
        _run([docker, "cp", f"{vm.container_id}:{container_path}", dest])
        return Path(dest).read_bytes()
    finally:
        Path(dest).unlink(missing_ok=True)


def exec_browser(vm: VmHandle, payload: dict, *, timeout_s: int = 180) -> dict:
    """Run one browser action inside the VM via the bundled worker script."""
    docker = _docker()
    blob = json.dumps(payload)
    argv = [
        docker,
        "exec",
        "-e",
        f"HARNESS_WORKSPACE={vm.workspace}",
        "-w",
        vm.workspace,
        vm.container_id,
        "python3",
        "/opt/vm_harness/browser_worker.py",
        blob,
    ]
    try:
        proc = subprocess.run(argv, text=True, capture_output=True, timeout=timeout_s)
        if proc.returncode != 0:
            return {
                "error": proc.stderr or proc.stdout or f"browser worker exit {proc.returncode}",
                "exit_code": proc.returncode,
            }
        try:
            return json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return {"raw": proc.stdout, "stderr": proc.stderr}
    except subprocess.TimeoutExpired:
        return {"error": "browser action timed out", "exit_code": 124}