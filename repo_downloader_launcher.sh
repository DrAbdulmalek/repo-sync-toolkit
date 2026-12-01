#!/usr/bin/env bash
# مشغّل منزّل المستودعات — رسومي إن أمكن، وإلا يفتح الطرفية بالوضع المرقّم
# يُستخدم من ملف .desktop في قائمة ابدأ، ويمكن استدعاؤه يدويًا أيضًا.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$SCRIPT_DIR/repo_downloader.py"
LOG_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOG_DIR"

has_gui() {
  python3 -c 'import tkinter' >/dev/null 2>&1 \
    && { [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; }
}

if has_gui; then
  exec python3 "$APP" "$@"
fi

# لا رسومية → افتح طرفية بالوضع المرقّم (رسالة إن لم توجد طرفية إطلاقًا)
TERM_BIN="$(command -v konsole || command -v gnome-terminal \
  || command -v xfce4-terminal || command -v xterm || true)"
if [ -z "$TERM_BIN" ]; then
  echo "✖ لا tkinter ولا طرفية مثبتة — ثبّت tk (pacman -S tk) أو طرفية." \
    | tee -a "$LOG_DIR/repo_downloader.log"
  exit 4
fi
case "$(basename "$TERM_BIN")" in
  konsole)         exec "$TERM_BIN" -e python3 "$APP" --cli ;;
  gnome-terminal)  exec "$TERM_BIN" -- python3 "$APP" --cli ;;
  xfce4-terminal)  exec "$TERM_BIN" -x python3 "$APP" --cli ;;
  *)               exec "$TERM_BIN" -e "python3 $APP --cli" ;;
esac
