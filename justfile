set shell := ["bash", "-euo", "pipefail", "-c"]

default: run

# Install backend + frontend deps
install:
    cd backend && uv sync --extra dev --extra ml --extra tts
    cd frontend && npm install

# Run API + UI together (Ctrl-C stops both)
run:
    #!/usr/bin/env bash
    trap 'kill 0' EXIT
    just api &
    just ui &
    wait

# API only, http://localhost:8000
api:
    cd backend && uv run uvicorn app.main:app --reload --port 8000

# UI only, http://localhost:5173
ui:
    cd frontend && npm run dev

# Backend + frontend tests
test:
    cd backend && uv run pytest -v
    cd frontend && npm test
