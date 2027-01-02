#!/bin/sh
# IronEye on this computer:  ./ironeye.sh [start | stop | status | check | uninstall [--keep | --delete]]
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python="$here/app/python/bin/python3"
unset PYTHONHOME PYTHONPATH || true
export PYTHONNOUSERSITE=1 PYTHONSAFEPATH=1

if [ ! -x "$python" ]; then
    echo "Extract the whole file first, then start IronEye from the extracted folder."
    echo "فك ضغط الملف كله الأول، وبعدها شغّل IronEye من المجلد الجديد."
    exit 1
fi

missing_parts() {
    for shell in "$here"/app/browser/chromium_headless_shell-*/*/*headless*shell; do
        [ -x "$shell" ] && ldd "$shell" 2>/dev/null | awk '/not found/ {print $1}' | sort -u
    done
}

case "${1:-start}" in
start)
    lacks=$(missing_parts | tr '\n' ' ')
    if [ -n "$lacks" ]; then
        echo "The browser for scans needs parts of the system that are not installed: $lacks"
        echo "متصفح الفحص محتاج أجزاء ناقصة من النظام: $lacks"
        echo "Debian, Ubuntu:  sudo apt install libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libdbus-1-3 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2"
        exit 1
    fi
    exec "$python" -m siteveriq.local open ;;
stop | status | check)
    exec "$python" -m siteveriq.local "$1" ;;
uninstall)
    data=keep
    case "${2:-}" in
    --keep) ;;
    --delete) data=delete ;;
    *)
        echo "This removes IronEye from this computer. Your scans, pictures and reports are kept, unless you type DELETE now. Ctrl+C changes nothing."
        echo "سيُزال IronEye من هذا الكمبيوتر. تبقى فحوصاتك وصورك وتقاريرك، إلا إذا كتبت DELETE الآن. ‏Ctrl+C لا يغيّر شيئًا."
        read -r answer
        [ "$answer" = DELETE ] && data=delete ;;
    esac
    "$python" -m siteveriq.local stop
    [ "$data" = delete ] && "$python" -m siteveriq.local forget --yes
    [ -f "$here/app/manifest.json" ] || exit 1
    cd /
    # Only the files of IronEye, in case something else was put into this folder. The folder goes when it is empty.
    rm -rf "$here/app"
    rm -f "$here/START HERE.txt" "$here/ابدأ من هنا.txt" "$here/ironeye.sh"
    rmdir "$here" 2>/dev/null || echo "Your own files in $here are still there."
    exit 0 ;;
*)
    sed -n 2p "$here/ironeye.sh"
    exit 2 ;;
esac
