# Comprehensible Input

Local Dutch learning app: import YouTube, pasted text, or `.epub`, read with line-synced audio, click words for Ollama glosses.

## Prerequisites

- Python 3.12+
- Node.js 20+
- [Ollama](https://ollama.com/) — word glosses (`ollama pull llama3.2`)
- [Piper](https://github.com/rhasspy/piper) + Dutch voice model — text lesson TTS (optional; stub audio without it)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — YouTube transcription (via optional `ml` deps)

## Install

```bash
# Backend
cd backend
pip install -e ".[dev,ml]"

# Frontend
cd ../frontend
npm install
```

Download a Dutch Piper model (example):

```bash
# Set PIPER_MODEL to the .onnx path after download
```

Whisper models download automatically on first YouTube import (`small` model).

## Run

Terminal 1 — API:

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

Terminal 2 — UI:

```bash
cd frontend
npm run dev
```

Open http://localhost:5173

## Environment variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `PIPER_BIN` | Piper executable | `piper` |
| `PIPER_MODEL` | Path to Piper `.onnx` voice model | unset → stub TTS |
| `OLLAMA_MODEL` | Ollama model for word glosses | `llama3.2` |

Example:

```bash
export PIPER_BIN=/usr/local/bin/piper
export PIPER_MODEL=$HOME/voices/nl_NL-mls-medium.onnx
export OLLAMA_MODEL=llama3.2
```

## Import API

- `POST /api/lessons/text` — JSON `{"title","text"}` or multipart with `title` + `file` (`.epub`)
- `POST /api/lessons/youtube` — JSON `{"url"}`

## Tests

```bash
cd backend && pytest -v
cd ../frontend && npm test
```
