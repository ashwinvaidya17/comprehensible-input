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
# Backend (uv manages the venv)
cd backend
uv sync --extra dev --extra ml --extra tts

# Frontend
cd ../frontend
npm install
```

Dutch Piper voice model goes under `models/` (gitignored). Point the API at it when starting:

```bash
export PIPER_MODEL=$PWD/models/nl_NL-ronnie-medium.onnx   # from repo root
# piper CLI comes from the tts extra (`uv run` puts it on PATH)
```

Whisper models download automatically on first YouTube import (`small` model).

## Run

With [`just`](https://github.com/casey/just):

```bash
just install   # one-time
just run       # API (:8000) + UI (:5173) together
```

Or run them separately in two terminals:

```bash
cd backend && uv run uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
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

- `POST /api/lessons/text` — JSON `{"title","text"}` or `{"url"}` (title from page), or multipart with `title` + `file` (`.epub`)
- `POST /api/lessons/youtube` — JSON `{"url"}`
- `DELETE /api/lessons/{id}` — remove lesson, segments, tokens, and media file

## Tests

```bash
cd backend && uv run pytest -v
cd ../frontend && npm test
```
