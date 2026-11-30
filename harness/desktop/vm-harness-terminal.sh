#!/usr/bin/env bash
set -euo pipefail
HARNESS_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=/dev/null
[ -f "$HOME/.hermes/.env" ] && set -a && source "$HOME/.hermes/.env" && set +a
cd "$HARNESS_ROOT"
if command -v vm-harness >/dev/null 2>&1; then
  :
elif [ -x "$HARNESS_ROOT/.venv/bin/vm-harness" ]; then
  export PATH="$HARNESS_ROOT/.venv/bin:$PATH"
else
  pip install -q -e "$HARNESS_ROOT" --break-system-packages 2>/dev/null || pip3 install -q -e "$HARNESS_ROOT"
fi
export VM_HARNESS_DEFAULT_MODEL="${VM_HARNESS_DEFAULT_MODEL:-nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free}"
export VM_HARNESS_VISION_MODEL="${VM_HARNESS_VISION_MODEL:-nvidia/nemotron-3.5-super-vl:free}"
exec bash --init-file <(cat "$HOME/.bashrc" 2>/dev/null; echo "echo 'VM harness — vm-harness run \"task\" -m ${VM_HARNESS_DEFAULT_MODEL}'"; echo "echo 'Workspace: $HARNESS_ROOT'"; echo "cd '$HARNESS_ROOT'")