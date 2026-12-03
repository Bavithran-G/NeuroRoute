#!/usr/bin/env bash
# One-command start: installs deps (first run), builds the UI if needed, serves everything on :8000.
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install -q -r backend/requirements.txt
if [ ! -f frontend/dist/index.html ]; then
  (cd frontend && npm install --no-audit --no-fund && npm run build)
fi
cd backend
echo "NeuroRoute → http://127.0.0.1:8000"
exec python3 -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
