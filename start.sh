#!/bin/bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [ ! -f "$ROOT/.venv/bin/python" ]; then
  echo "Kurulum bulunamadı. Önce bash setup.sh çalıştırın." >&2
  exit 1
fi
exec "$ROOT/.venv/bin/python" "$ROOT/launch.py"
