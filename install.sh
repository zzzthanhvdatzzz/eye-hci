#!/usr/bin/env bash
set -euo pipefail

echo "=== Eye HCI · Iris Studio — Cài đặt nhanh ==="

PYTHON_BIN=""
for candidate in python3.11 python3.12 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "Không tìm thấy Python 3. Vui lòng cài Python 3.11 từ https://www.python.org/downloads/"
  exit 1
fi

echo "Sử dụng: $($PYTHON_BIN --version)"

if [ ! -d ".venv" ]; then
  "$PYTHON_BIN" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt

echo ""
echo "Cài đặt hoàn tất!"
echo "  • Chạy trên trình duyệt:     .venv/bin/python step6_hci.py"
echo "  • Chạy ứng dụng Desktop:     .venv/bin/python step6_hci.py --desktop"
