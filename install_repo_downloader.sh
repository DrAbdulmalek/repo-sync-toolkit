#!/usr/bin/env bash
# مثبّت قائمة ابدأ لمنزّل المستودعات (Manjaro/KDE/GNOME/XFCE — freedesktop)
# يثبّت: ملف .desktop + الأيقونة في hicolor + أذونات التنفيذ، ثم يحدّث قاعدة البيانات.
# الوضع الصامت:  bash install_repo_downloader.sh --uninstall  لإزالتها
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS_DIR="${HOME}/.local/share/applications"
ICON_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
DESKTOP_FILE="${APPS_DIR}/repo-downloader.desktop"
ICON_NAME="repo-downloader"

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$DESKTOP_FILE" "${ICON_DIR}/${ICON_NAME}.svg"
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" || true
  echo "✓ أُزيل المدخل والأيقونة من قائمة ابدأ."
  exit 0
fi

[ -f "$SCRIPT_DIR/repo_downloader.py" ] || { echo "✖ repo_downloader.py غير موجود بجانب المثبّت"; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "✖ python3 غير متاح"; exit 1; }
command -v git >/dev/null 2>&1 || { echo "✖ git غير متاح"; exit 1; }

chmod +x "$SCRIPT_DIR/repo_downloader.py" "$SCRIPT_DIR/repo_downloader_launcher.sh"
mkdir -p "$APPS_DIR" "$ICON_DIR"
cp "$SCRIPT_DIR/repo-downloader.svg" "${ICON_DIR}/${ICON_NAME}.svg"

# python3 المستخدم في Exec (إن وُجد venv مفضل يمكن تعديله هنا)
PY_BIN="$(command -v python3)"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=منزّل المستودعات
Name[en]=Repo Downloader
GenericName=GitHub Sync Tool
Comment=استنساخ المستودعات الجديدة فقط دون إعادة تنزيل الموجود
Comment[en]=Clone only NEW GitHub repos; existing ones are always skipped
Exec=${SCRIPT_DIR}/repo_downloader_launcher.sh
TryExec=${PY_BIN}
Path=${SCRIPT_DIR}
Icon=${ICON_NAME}
Terminal=false
Categories=Development;Network;ProjectManagement;
Keywords=git;github;clone;sync;repos;مزامنة;
StartupNotify=true
StartupWMClass=repodownloader
EOF

chmod 644 "$DESKTOP_FILE"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" || true
command -v gtk-update-icon-cache >/dev/null 2>&1 \
  && gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" >/dev/null 2>&1 || true

# تحقق فوري
FAIL=0
grep -q "^Exec=" "$DESKTOP_FILE" || { echo "✖ Exec مفقود في .desktop"; FAIL=1; }
[ -f "${ICON_DIR}/${ICON_NAME}.svg" ] || { echo "✖ الأيقونة لم تُنسخ"; FAIL=1; }
python3 -c "import ast; ast.parse(open('$SCRIPT_DIR/repo_downloader.py').read())" \
  || { echo "✖ فحص صياغة التطبيق فشل"; FAIL=1; }
python3 -c 'import tkinter' >/dev/null 2>&1 \
  && echo "ℹ tkinter متاح → التشغيل من القائمة سيفتح النافذة الرسومية" \
  || echo "ℹ tkinter غير مثبت → التشغيل من القائمة سيفتح الطرفية المرقّمة (اختياري: pacman -S tk)"
[ "$FAIL" = 0 ] && echo "✓ ثُبّت «منزّل المستودعات» في قائمة ابدأ: $DESKTOP_FILE" \
  || { echo "✖ فشل التثبيت — راجع الرسائل أعلاه"; exit 1; }
