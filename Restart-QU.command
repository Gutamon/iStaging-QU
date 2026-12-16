#!/bin/zsh
set -eu
unsetopt BG_NICE
cd "${0:A:h}"
python="$PWD/backend/.venv/bin/python"
if [[ ! -x "$python" ]]; then
  base_python=python3
  if command -v python3.12 >/dev/null 2>&1; then
    base_python=python3.12
  fi
  if ! "$base_python" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    echo "QU 需要 Python 3.12 以上。請安裝 Python 後再執行。"
    exit 1
  fi
  "$base_python" -m venv backend/.venv
fi
if ! "$python" -c 'import openpyxl, networkx' 2>/dev/null; then
  "$python" -m pip install -r backend/requirements.txt
fi
pid=$(lsof -nP -tiTCP:8766 -sTCP:LISTEN || true)
if [[ -n "$pid" ]]; then
  if [[ "$pid" != <-> ]] || [[ "$(ps -p "$pid" -o command=)" != *qu_shop.py* ]] || ! lsof -a -p "$pid" -d cwd -Fn | grep -Fxq -e "n$PWD" -e "n$PWD/backend"; then
    echo "8766 正由其他服務使用，請先確認該服務。"
    exit 1
  fi
  kill -TERM "$pid"
  sleep 1
fi
(
  for i in {1..40}; do
    if curl -fsS http://127.0.0.1:8766/health >/dev/null 2>&1; then
      open http://localhost:8766/tour
      exit 0
    fi
    sleep 0.25
  done
) &
exec "$python" backend/qu_shop.py
