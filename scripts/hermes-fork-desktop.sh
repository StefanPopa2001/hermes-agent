#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# GNOME Wayland + Vulkan often breaks Electron GPU (dri_gbm); config also has desktop.ozone_platform_hint: x11.
export ELECTRON_OZONE_PLATFORM_HINT="${ELECTRON_OZONE_PLATFORM_HINT:-x11}"
H="$ROOT/.hermes/bin/hermes"
if compgen -G "$ROOT/apps/desktop/release/linux-unpacked/"'[Hh]ermes' >/dev/null; then
  exec "$H" desktop --skip-build "$@"
fi
exec "$H" desktop "$@"
