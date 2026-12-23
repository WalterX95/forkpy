#!/bin/bash
# Costruisce forkpy_<versione>_amd64.deb: eseguibile autonomo (PyInstaller) + icone + voce di menu.
# Uso: packaging/build-deb.sh [versione]
set -euo pipefail

VERSION="${1:-1.0.0}"
MAINTAINER="${FORKPY_MAINTAINER:-ForkPy <forkpy@localhost>}"
HERE="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
WORK="${FORKPY_BUILD_DIR:-/tmp/forkpy-build}"
DIST="$WORK/dist"
ROOT="$WORK/root"
OUT="$HERE/dist"

echo "==> 1/3 eseguibile (PyInstaller)"
rm -rf "$ROOT"
if [ ! -x "$DIST/forkpy/forkpy" ]; then
    "$HERE/.venv/bin/pyinstaller" --noconfirm --clean --windowed --name forkpy \
        --distpath "$DIST" --workpath "$WORK/build" --specpath "$WORK" \
        --exclude-module tkinter --exclude-module PySide6.QtQml \
        --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQuick3D \
        --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtWebEngineCore \
        --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtCharts \
        --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtPdf \
        --exclude-module PySide6.QtTest --exclude-module numpy --exclude-module PIL \
        "$HERE/app.py"
    # traduzioni Qt non usate
    find "$DIST/forkpy/_internal/PySide6/Qt/translations" -name '*.qm' \
         ! -name 'qt_it*' ! -name 'qtbase_it*' -delete 2>/dev/null || true
fi

echo "==> 2/3 albero del pacchetto"
install -d "$ROOT/opt/forkpy" "$ROOT/usr/bin" "$ROOT/usr/share/applications" \
           "$ROOT/usr/share/doc/forkpy" "$ROOT/usr/share/icons/hicolor/scalable/apps" \
           "$ROOT/DEBIAN"
cp -a "$DIST/forkpy/." "$ROOT/opt/forkpy/"
for s in 16 22 24 32 48 64 128 256 512; do
    install -D -m644 "$HERE/packaging/icons/$s.png" \
        "$ROOT/usr/share/icons/hicolor/${s}x${s}/apps/forkpy.png"
done
install -m644 "$HERE/packaging/forkpy.svg" \
    "$ROOT/usr/share/icons/hicolor/scalable/apps/forkpy.svg"

cat > "$ROOT/usr/bin/forkpy" <<'SH'
#!/bin/sh
exec /opt/forkpy/forkpy "$@"
SH
chmod 755 "$ROOT/usr/bin/forkpy"

cat > "$ROOT/usr/share/applications/forkpy.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=ForkPy
GenericName=Client git
Comment=Interfaccia grafica per git, in stile Fork
Comment[en]=Graphical git client in the style of Fork
Exec=forkpy %f
Icon=forkpy
Terminal=false
Categories=Development;RevisionControl;
Keywords=git;commit;branch;merge;diff;versionamento;
StartupNotify=true
DESK

install -m644 "$HERE/README.md" "$ROOT/usr/share/doc/forkpy/README.md"
install -m644 "$HERE/LICENSE" "$ROOT/usr/share/doc/forkpy/copyright" 2>/dev/null || true
printf 'forkpy (%s) stable; urgency=low\n\n  * Versione %s.\n\n -- %s  %s\n' \
    "$VERSION" "$VERSION" "$MAINTAINER" "$(date -R)" \
    | gzip -9n > "$ROOT/usr/share/doc/forkpy/changelog.Debian.gz"

SIZE=$(du -sk "$ROOT" | cut -f1)
cat > "$ROOT/DEBIAN/control" <<CTRL
Package: forkpy
Version: $VERSION
Section: vcs
Priority: optional
Architecture: amd64
Depends: git, libxcb-cursor0, libxcb-xinerama0, libxkbcommon-x11-0, libgl1, libegl1, libfontconfig1, libdbus-1-3
Recommends: xdg-utils
Installed-Size: $SIZE
Maintainer: $MAINTAINER
Description: client git grafico in stile Fork
 ForkPy mostra la storia del repository come un grafo a corsie colorate e
 permette di lavorare con git senza riga di comando: stage e unstage dei
 file, commit e amend, branch, merge, rebase, cherry-pick, revert, reset,
 stash, tag, fetch, pull e push, con diff colorato affiancato.
 .
 L'eseguibile è autonomo: include Qt 6 e l'interprete Python, quindi non
 richiede né pip né un ambiente virtuale.
CTRL

cat > "$ROOT/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    [ -x /usr/bin/update-desktop-database ] && update-desktop-database -q /usr/share/applications || true
    [ -x /usr/bin/gtk-update-icon-cache ] && gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
fi
exit 0
POST
cat > "$ROOT/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
if [ "$1" = remove ] || [ "$1" = purge ]; then
    [ -x /usr/bin/update-desktop-database ] && update-desktop-database -q /usr/share/applications || true
    [ -x /usr/bin/gtk-update-icon-cache ] && gtk-update-icon-cache -qtf /usr/share/icons/hicolor || true
fi
exit 0
POSTRM
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/postrm"

echo "==> 3/3 pacchetto"
mkdir -p "$OUT"
DEB="$OUT/forkpy_${VERSION}_amd64.deb"
fakeroot dpkg-deb --build -Zxz "$ROOT" "$DEB" >/dev/null
echo "Creato: $DEB  ($(du -h "$DEB" | cut -f1))"
echo "Installa con:  sudo apt install $DEB"
