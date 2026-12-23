#!/bin/sh
# Builds the web app and starts Monarch Market Intelligence (MMI) at http://127.0.0.1:8000
set -e
cd "$(dirname "$0")"
(cd frontend && bun install --frozen-lockfile && bun run build)
cd backend
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
