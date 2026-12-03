#!/bin/bash

ROOT="$(cd "$(dirname "$0")" && pwd)"
pid=""

stop_project() {
  if [ -n "$pid" ]; then
    if kill -0 "$pid" 2>/dev/null; then
      echo "Proje durduruluyor..."
      kill -TERM "$pid" 2>/dev/null || true
    fi
    wait "$pid" 2>/dev/null || true
    pid=""
    echo "Proje durduruldu."
  else
    echo "Proje bu menüden başlatılmamış."
  fi
}

trap 'if [ -n "$pid" ]; then stop_project; fi' EXIT
trap 'exit 130' INT TERM

while true; do
  if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then
    wait "$pid" 2>/dev/null || true
    pid=""
    echo "Proje durdu. Yukarıdaki mesajları kontrol edin."
  fi

  echo
  echo "=== Video Transkript ==="
  echo "1) Projeyi başlat"
  echo "2) Projeyi durdur"
  echo "3) Çıkış"
  printf "Seçiminiz: "
  if ! IFS= read -r choice; then
    break
  fi

  case "$choice" in
    1)
      if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        echo "Proje zaten çalışıyor veya başlatılıyor."
      else
        echo "Proje başlatılıyor. Hazır olduğunda: http://127.0.0.1:8765"
        bash "$ROOT/start.sh" &
        pid=$!
      fi
      ;;
    2) stop_project ;;
    3) break ;;
    *) echo "Geçersiz seçim. 1, 2 veya 3 girin." ;;
  esac
done
