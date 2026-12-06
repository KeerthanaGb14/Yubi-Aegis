#!/usr/bin/env bash
set -euo pipefail
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip==25.3
pip install -r backend/requirements-dev.lock
mkdir -p data
export PYTHONPATH=backend/src
export DATABASE_URL=sqlite:///./data/yubi_aegis.db
uvicorn yubi_aegis.main:app --app-dir backend/src --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT
cd frontend
npm install
npm run dev
