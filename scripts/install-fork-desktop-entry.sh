#!/usr/bin/env bash
# Install ONE app-menu entry for this checkout without overwriting com.nousresearch.hermes.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_ID="com.starco.hermes-fork"
NAME="Hermes Fork"
HERMES_BIN="$ROOT/.hermes/bin/hermes"
ICON_SRC="$ROOT/apps/desktop/assets/icon.png"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"

if [[ ! -x "$HERMES_BIN" ]]; then
  echo "Bootstrap this checkout first: source ./activate" >&2
  exit 1
fi

mkdir -p "$APPS_DIR" "$ICONS_DIR"
if [[ -f "$ICON_SRC" ]]; then
  cp -f "$ICON_SRC" "$ICONS_DIR/${APP_ID}.png"
  gtk-update-icon-cache -f -t "${ICONS_DIR%/256x256/apps}/.." 2>/dev/null || true
  ICON_LINE="Icon=${APP_ID}"
else
  ICON_LINE="Icon=hermes"
fi

if compgen -G "$ROOT/apps/desktop/release/linux-unpacked/"'[Hh]ermes' >/dev/null; then
  DESKTOP_TAIL="desktop --skip-build"
else
  DESKTOP_TAIL="desktop"
fi

WRAPPER="$ROOT/scripts/hermes-fork-desktop.sh"
cat >"$WRAPPER" <<'WRAP'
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
WRAP
chmod 755 "$WRAPPER"

DESKTOP_FILE="$APPS_DIR/${APP_ID}.desktop"
cat >"$DESKTOP_FILE" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=${NAME}
GenericName=Hermes Desktop (fork)
Comment=Hermes from your fork at workspace/hermes-agent (vm-harness branch)
Exec=${WRAPPER}
TryExec=${WRAPPER}
${ICON_LINE}
Terminal=false
Categories=Utility;
Keywords=hermes;agent;fork;
StartupNotify=true
StartupWMClass=com.nousresearch.hermes
EOF
chmod 755 "$DESKTOP_FILE"
gio set "$DESKTOP_FILE" metadata::trusted true 2>/dev/null || true
update-desktop-database "$APPS_DIR" 2>/dev/null || true

echo "Installed: $DESKTOP_FILE"
echo "Search the app menu for: ${NAME}"