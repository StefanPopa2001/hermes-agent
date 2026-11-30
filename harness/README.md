# VM harness for agent tool-calling

Lightweight harness (fork add-on) so **any OpenAI-compatible, tool-calling model** (OpenRouter, local proxy, etc.) can drive an agent whose **shell and browser tools run inside a dedicated Docker VM**, not on your host.

Hermes itself already supports Docker / Modal / Daytona sandboxes for its built-in `terminal` and `browser_exec` tools. This package is a **minimal standalone loop** for other stacks, quick experiments, and embedding—without starting the full Hermes gateway.

## Desktop (this machine)

On `~/Desktop`:

| Shortcut | What it does |
|----------|----------------|
| **Hermes** | Upstream Hermes Desktop (`~/.local/bin/hermes desktop`) |
| **Hermes VM Harness** | Konsole in the harness workspace |
| **Hermes VM Harness Tests** | Runs `vm-harness test` (free OpenRouter vision + VM smoke) |
| **Hermes install (folder)** | Opens `~/.hermes/hermes-agent` |
| **Hermes VM Harness (fork) (folder)** | Opens `~/workspace/hermes-agent` |

Default free models: agent `particle-ai/particle-1:free` or `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, vision `nvidia/nemotron-3.5-super-vl:free` (override via `VM_HARNESS_*_MODEL`).

## Quick start

```bash
cd harness
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

# Uses OPENROUTER_API_KEY from ~/.hermes/.env if present
export OPENROUTER_API_KEY=sk-or-...

vm-harness run "Open https://example.com and summarize the page in three bullets" \
  -m anthropic/claude-sonnet-4
```

### Default VM image

`mcr.microsoft.com/playwright/python:v1.49.1-noble` (Chromium + Python Playwright preinstalled).

Override:

```bash
export VM_HARNESS_IMAGE=nousresearch/hermes-sandbox:desktop
```

That image matches what Hermes uses for `terminal.backend: docker` (richer desktop stack).

## Tools exposed to the model

| Tool | Runs in VM |
|------|------------|
| `run_shell` | bash |
| `browser_navigate` | Playwright Chromium |
| `browser_click` / `browser_type` | Playwright |
| `browser_snapshot` | accessibility tree (token-efficient) |
| `browser_screenshot` | PNG in VM workspace |

Credentials stay on the **host** (OpenRouter key is never forwarded into the container). Treat untrusted pages as prompt-injection risks; restrict outbound network if you need stronger isolation (`docker network` / firewall).

## CLI

```bash
vm-harness list
vm-harness ensure my-agent-id
vm-harness destroy my-agent-id
vm-harness run -a my-agent-id -m openai/gpt-4.1 "…"
```

Per-agent state: `~/.vm-harness/<agent-id>/` (bind-mounted to `/workspace/vm-harness/<agent-id>` in the container).

## Use with full Hermes

On this fork you can run the **full** agent in a sandbox instead of only this mini-loop:

```yaml
# ~/.hermes/config.yaml (or a dedicated profile)
terminal:
  backend: docker
  cwd: /workspace
  docker_image: nousresearch/hermes-sandbox:desktop
  docker_mount_cwd_to_workspace: true
  docker_run_as_host_user: true
```

Then `hermes chat` with OpenRouter configured uses Hermes tools inside the VM.

## Architecture

```mermaid
flowchart LR
  subgraph host [Host]
    LLM[OpenRouter API]
    Loop[vm_harness loop]
    Loop --> LLM
    Loop --> DockerCLI[docker exec]
  end
  subgraph vm [Per-agent container]
    Bash[bash]
    PW[Playwright Chromium]
    DockerCLI --> Bash
    DockerCLI --> PW
  end
```

## Development

```bash
# Smoke: start VM only
vm-harness ensure smoke-test
docker exec -it vm-harness-smoke-test bash
vm-harness destroy smoke-test
```

Upstream: [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent). This directory is maintained on [StefanPopa2001/hermes-agent](https://github.com/StefanPopa2001/hermes-agent).