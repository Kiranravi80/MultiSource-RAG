#!/usr/bin/env bash
# One-command local startup (no Docker) — runs backend (FastAPI) and
# frontend (Vite) together, no login/auth anywhere.
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ ! -f "$ROOT_DIR/.env" ]; then
  echo "⚠️  No .env found. Copy .env.example to .env and fill in GROQ_API_KEY + MONGODB_URI first."
  exit 1
fi

echo "==> Setting up backend virtualenv (first run only)..."
cd "$ROOT_DIR/backend"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

echo "==> Starting backend (FastAPI) on :8000..."
cp "$ROOT_DIR/.env" "$ROOT_DIR/backend/.env"
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

cd "$ROOT_DIR/frontend"
if [ ! -d "node_modules" ]; then
  echo "==> Installing frontend deps (first run only)..."
  npm install
fi

echo "==> Starting frontend (Vite) on :5173..."
npm run dev &
FRONTEND_PID=$!

trap "kill $BACKEND_PID $FRONTEND_PID" EXIT
echo ""
echo "✅ Backend:  http://localhost:8000"
echo "✅ Frontend: http://localhost:5173"
echo "Press Ctrl+C to stop both."
wait
