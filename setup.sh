#!/bin/bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
if command -v python3.11 >/dev/null 2>&1; then
  PYTHON=python3.11
elif command -v python3.12 >/dev/null 2>&1; then
  PYTHON=python3.12
else
  echo "Python 3.11 veya 3.12 bulunamadı. Kurulum için README'ye bakın." >&2
  exit 1
fi
exec "$PYTHON" "$ROOT/setup.py" "$@"
