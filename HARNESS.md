# Agent VM harness (fork add-on)

This fork adds a minimal **VM harness** under [`harness/`](./harness/) so OpenRouter (or any OpenAI-compatible) tool-calling model can run with an isolated Docker VM per agent.

See **[harness/README.md](./harness/README.md)** for install and usage.

Upstream Hermes already supports Docker sandboxes via `terminal.backend: docker`; the harness is for lightweight loops and non-Hermes agents.