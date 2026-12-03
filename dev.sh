#!/usr/bin/env bash
# Development: API with reload on :8000 and Vite dev server on :5173 (proxies /api).
set -euo pipefail
cd "$(dirname "$0")"
(cd backend && python3 -m uvicorn app.main:app --reload --port 8000) &
API=$!
trap 'kill $API' EXIT
cd frontend && npm run dev
