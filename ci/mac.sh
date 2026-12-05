#!/bin/sh
# Как ученик на Mac: ZIP в «Загрузках» с карантином, распаковка, START.command, установка, кабинет.
set -eu
ZIP="$1"; OUT="$2"; CI="$(cd "$(dirname "$0")" && pwd)"
echo "== Машина"; sw_vers; uname -m; python3 --version; which python3
python3 -c "import tkinter;print('tkinter',tkinter.TkVersion)"
mkdir -p "$HOME/Downloads"; NAME=$(basename "$ZIP"); cp "$ZIP" "$HOME/Downloads/$NAME"
Q="0083;$(printf %x "$(date +%s)");Safari;$(uuidgen)"
xattr -w com.apple.quarantine "$Q" "$HOME/Downloads/$NAME"
cd "$HOME/Downloads"; mkdir -p "$HOME/Shtirlits-ucheb"
ditto -x -k "$NAME" "$HOME/Shtirlits-ucheb"
ls -la "$HOME/Shtirlits-ucheb"
ROOT=$(find "$HOME/Shtirlits-ucheb" -maxdepth 2 -name START.command -exec dirname {} \;)
echo "ROOT=$ROOT"
test -x "$ROOT/START.command" && echo "START.command исполняемый: да" || { echo "ОШИБКА: нет executable-bit"; exit 1; }
find "$ROOT" -exec xattr -w com.apple.quarantine "$Q" {} + 
PYBIN=$(command -v python3.13 || command -v python3)
"$PYBIN" "$CI/proverka.py" "$ROOT" "$OUT"
echo "== START.command: окно установщика запускается (проверка 12 секунд)"
cd "$ROOT"; ( sh ./START.command > "$HOME/start.log" 2>&1 & echo $! > "$HOME/start.pid" ); sleep 12
if pgrep -f "install.py --launch" >/dev/null; then echo "START.command: окно установщика запущено"; pkill -f "install.py --launch" || true; else echo "START.command: процесс уже завершился, журнал:"; cat "$HOME/start.log"; fi
