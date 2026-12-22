#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_NAME="Sadovix"
VERSION="1.0.0"
APPDIR="$PROJECT_DIR/build/${APP_NAME}.AppDir"
DIST_DIR="$PROJECT_DIR/dist"
OUT_APPIMAGE="$DIST_DIR/${APP_NAME}-${VERSION}-x86_64.AppImage"
TOOL="${APPIMAGETOOL:-$HOME/.cache/sadovix-build/appimagetool}"

if [ ! -x "$TOOL" ]; then
    echo "appimagetool not found at $TOOL" >&2
    exit 1
fi

rm -rf "$APPDIR"
mkdir -p \
    "$APPDIR/usr/share/sadovix" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
    "$APPDIR/usr/share/applications" \
    "$DIST_DIR"

cp "$PROJECT_DIR/main.py" "$PROJECT_DIR/requirements.txt" "$PROJECT_DIR/README.md" "$APPDIR/usr/share/sadovix/"
cp -r "$PROJECT_DIR/core" "$PROJECT_DIR/ui" "$PROJECT_DIR/assets" "$APPDIR/usr/share/sadovix/"
find "$APPDIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$APPDIR" -type f -name "*.pyc" -delete 2>/dev/null || true

# Icons (top-level + .DirIcon + hicolor)
cp "$PROJECT_DIR/assets/sadovix.svg" "$APPDIR/sadovix.svg"
cp "$PROJECT_DIR/assets/sadovix.svg" "$APPDIR/.DirIcon"
cp "$PROJECT_DIR/assets/sadovix.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/sadovix.svg"

cat > "$APPDIR/sadovix.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Sadovix
GenericName=AI Voice Assistant
Comment=Smart voice and vision AI desktop agent (Linux)
Exec=AppRun
Icon=sadovix
Terminal=false
Categories=Utility;
Keywords=AI;Voice;Assistant;Sadovix;Uzbek;
StartupNotify=true
EOF
cp "$APPDIR/sadovix.desktop" "$APPDIR/usr/share/applications/sadovix.desktop"

cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
APP_DIR="$HERE/usr/share/sadovix"
USER_VENV="$HOME/.local/share/sadovix/venv"
MARKER="$USER_VENV/.deps_ready_v1"

if [ ! -f "$MARKER" ]; then
    mkdir -p "$(dirname "$USER_VENV")"
    if [ ! -x "$USER_VENV/bin/python3" ]; then
        python3 -m venv --system-site-packages "$USER_VENV"
    fi
    if command -v zenity >/dev/null 2>&1 && [ -n "${DISPLAY:-}" ]; then
        "$USER_VENV/bin/pip" install --quiet --upgrade pip >/dev/null 2>&1 || true
        (
            echo "# Sadovix dependencies are installing..."
            "$USER_VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
        ) | zenity --progress --pulsate --auto-close --no-cancel --title="Sadovix" --text="First launch: preparing voice & AI libraries..." || true
    else
        "$USER_VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt" || true
    fi
    touch "$MARKER"
fi

exec "$USER_VENV/bin/python3" "$APP_DIR/main.py" "$@"
EOF
chmod 0755 "$APPDIR/AppRun" "$APPDIR/usr/share/sadovix/main.py"

ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" "$APPDIR" "$OUT_APPIMAGE"
chmod 0755 "$OUT_APPIMAGE"
echo "BUILT_APPIMAGE: $OUT_APPIMAGE"
ls -lh "$OUT_APPIMAGE"
