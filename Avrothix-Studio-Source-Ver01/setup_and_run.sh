#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo
echo "🚀 Cài đặt môi trường và chạy Web UI"
echo "   📂 Repo: $ROOT_DIR"
echo

if [ ! -d ".venv" ]; then
  echo "🐍 Tạo virtualenv .venv..."
  python3 -m venv .venv
else
  echo "✅ Đã có virtualenv .venv"
fi

echo "🔌 Kích hoạt virtualenv..."
source ".venv/bin/activate"

echo "📦 Cài Python dependencies..."
python3 -m pip install -r requirements.txt

echo "🎭 Cài Playwright Chromium..."
python3 -m playwright install chromium

echo
echo "🌐 Khởi động Web UI..."
exec python3 web_server.py "$@"
