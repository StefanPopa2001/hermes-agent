#!/usr/bin/env bash
set -euo pipefail
HARNESS_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=/dev/null
[ -f "$HOME/.hermes/.env" ] && set -a && source "$HOME/.hermes/.env" && set +a
cd "$HARNESS_ROOT"
if ! command -v vm-harness >/dev/null 2>&1; then
  pip install -q -e "$HARNESS_ROOT" --break-system-packages 2>/dev/null || pip3 install -q -e "$HARNESS_ROOT"
fi
export VM_HARNESS_VISION=1
exec python3 -m pytest tests/test_vision_integration.py -v --tb=short "$@"