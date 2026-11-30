#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LAB=0
API_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --lab|-Lab) LAB=1 ;;
    --api-only|-ApiOnly) API_ONLY=1 ;;
  esac
done

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN=python
fi

if [[ ! -d .venv ]]; then
  echo "[verifly] Creating virtualenv..."
  "$PYTHON_BIN" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "[verifly] Installing Python dependencies..."
pip install -U pip wheel >/dev/null
pip install -e ".[dev]"

echo "[verifly] Ensuring model weights..."
python scripts/download_models.py

mkdir -p backend/data/artifacts

if [[ "$LAB" -eq 1 ]]; then
  echo "[verifly] Starting cv2 YOLO lab harness..."
  exec python scripts/lab_webcam.py
fi

export VERIFLY_API_KEY="${VERIFLY_API_KEY:-change-me-in-production}"
HOST="${VERIFLY_HOST:-0.0.0.0}"
PORT="${VERIFLY_PORT:-8000}"

echo "[verifly] Starting API on http://${HOST}:${PORT}"
uvicorn backend.app.main:app --host "$HOST" --port "$PORT" --reload &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT

if [[ "$API_ONLY" -eq 1 ]]; then
  wait "$API_PID"
  exit 0
fi

if command -v npm >/dev/null 2>&1; then
  if [[ ! -d node_modules ]]; then
    echo "[verifly] Installing frontend dependencies..."
    npm install
  fi
  export VITE_LIVENESS_API_URL="${VITE_LIVENESS_API_URL:-http://127.0.0.1:${PORT}}"
  export VITE_LIVENESS_API_KEY="${VITE_LIVENESS_API_KEY:-$VERIFLY_API_KEY}"
  echo "[verifly] Starting Vite UI..."
  npm run dev
else
  echo "[verifly] npm not found — API only"
  wait "$API_PID"
fi
