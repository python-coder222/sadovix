#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_NAME="sadovix"
VERSION="1.0.0"
ARCH="all"
BUILD_ROOT="$PROJECT_DIR/build/${PKG_NAME}_${VERSION}_${ARCH}"
DIST_DIR="$PROJECT_DIR/dist"
DEB_PATH="$DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"

rm -rf "$BUILD_ROOT"
mkdir -p \
    "$BUILD_ROOT/DEBIAN" \
    "$BUILD_ROOT/opt/$PKG_NAME" \
    "$BUILD_ROOT/usr/bin" \
    "$BUILD_ROOT/usr/share/applications" \
    "$BUILD_ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$DIST_DIR"

cp "$PROJECT_DIR/main.py" "$PROJECT_DIR/requirements.txt" "$PROJECT_DIR/README.md" "$BUILD_ROOT/opt/$PKG_NAME/"
cp -r "$PROJECT_DIR/core" "$PROJECT_DIR/ui" "$PROJECT_DIR/assets" "$BUILD_ROOT/opt/$PKG_NAME/"
find "$BUILD_ROOT" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$BUILD_ROOT" -type f -name "*.pyc" -delete 2>/dev/null || true

cp "$PROJECT_DIR/assets/sadovix.svg" "$BUILD_ROOT/usr/share/icons/hicolor/scalable/apps/sadovix.svg"

cat > "$BUILD_ROOT/usr/bin/sadovix" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/opt/sadovix"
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
            echo "# Sadovix kutubxonalari tayyorlanmoqda..."
            "$USER_VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
        ) | zenity --progress --pulsate --auto-close --no-cancel --title="Sadovix" --text="Birinchi ishga tushirish: ovoz va AI kutubxonalari o'rnatilmoqda..." || true
    else
        "$USER_VENV/bin/pip" install --quiet -r "$APP_DIR/requirements.txt" || true
    fi
    touch "$MARKER"
fi

exec "$USER_VENV/bin/python3" "$APP_DIR/main.py" "$@"
EOF
chmod 0755 "$BUILD_ROOT/usr/bin/sadovix" "$BUILD_ROOT/opt/$PKG_NAME/main.py"

cat > "$BUILD_ROOT/usr/share/applications/sadovix.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Sadovix
GenericName=AI Voice Assistant
Comment=Ovozli va ekranni ko'ruvchi AI yordamchi (Linux)
Exec=sadovix
Icon=sadovix
Terminal=false
Categories=Utility;
Keywords=AI;Voice;Assistant;Sadovix;Uzbek;
StartupNotify=true
EOF

INSTALLED_KB="$(du -sk "$BUILD_ROOT/opt" "$BUILD_ROOT/usr" | awk '{s+=$1} END {print s}')"
cat > "$BUILD_ROOT/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_KB}
Depends: python3 (>= 3.10), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, python3-pil, python3-requests, python3-aiohttp, python3-venv, ffmpeg, alsa-utils, espeak
Recommends: zenity, pulseaudio-utils
Maintainer: Sadovix <noreply@local>
Description: Sadovix - Smart Voice and Vision AI Desktop Agent for Linux
 Floating dark glassmorphic AI assistant for Ubuntu, Xubuntu, Debian, Mint.
 Pick any AI provider (Gemini, OpenAI, OpenRouter, Groq, DeepSeek, Ollama)
 with automatic best-model selection, live Uzbek/Russian/English voice preview,
 screen vision, X11 control, and click-through overlays.
EOF

cat > "$BUILD_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$BUILD_ROOT/DEBIAN/postinst"

cat > "$BUILD_ROOT/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$BUILD_ROOT/DEBIAN/postrm"

dpkg-deb --build --root-owner-group "$BUILD_ROOT" "$DEB_PATH"
echo "BUILT: $DEB_PATH"
ls -lh "$DEB_PATH"
