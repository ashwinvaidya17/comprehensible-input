# Comprehensible Input

Local Dutch learning app: import YouTube, pasted text, or `.epub`, read with line-synced audio, click words for Gemini (or Ollama) glosses.

## Prerequisites

- Python 3.12+
- Node.js 20+
- [Gemini API key](https://aistudio.google.com/apikey) — glosses, text-lesson TTS, and YouTube STT when Whisper isn’t installed
- Optional: [Ollama](https://ollama.com/) glosses; [Piper](https://github.com/rhasspy/piper) TTS; [faster-whisper](https://github.com/SYSTRAN/faster-whisper) via `--extra ml`

## Install

```bash
# Backend (uv manages the venv)
cd backend
uv sync --extra dev --extra ml --extra tts

# Frontend
cd ../frontend
npm install
```

With `GEMINI_API_KEY` in `.env`: glosses → `gemini-3.8-flash`, TTS → `gemini-3.8-flash-lite-tts`, YouTube STT → `gemini-3.5-transcribe` when Whisper isn’t installed. Force providers with `GLOSS_PROVIDER` / `TTS_PROVIDER` / `TRANSCRIBE_PROVIDER`.

## Run

Terminal 1 — API:

```bash
cd backend
uv run uvicorn app.main:app --reload --port 8001
```

Terminal 2 — UI:

```bash
cd frontend
npm run dev
```

Open http://localhost:5173

## Environment variables

Copy `.env.example` → `.env` at the repo root (gitignored). The backend loads it on startup.

| Variable | Purpose | Default |
|----------|---------|---------|
| `GEMINI_API_KEY` | Google AI Studio key | unset → Ollama glosses + stub/Piper TTS |
| `GEMINI_MODEL` | Gloss model | `gemini-3.8-flash` |
| `GEMINI_TTS_MODEL` | TTS model | `gemini-3.8-flash-lite-tts` |
| `GEMINI_TTS_VOICE` | Prebuilt voice name | `Kore` |
| `GEMINI_TRANSCRIBE_MODEL` | YouTube STT model | `gemini-3.5-transcribe` |
| `GEMINI_TRANSCRIBE_FALLBACK_MODEL` | Used after 503/429 on STT | `GEMINI_MODEL` / `gemini-3.8-flash` |
| `GLOSS_PROVIDER` | Force `gemini` or `ollama` | auto (Gemini if key set) |
| `TTS_PROVIDER` | Force `gemini` or `piper` | auto (Gemini if key set) |
| `TRANSCRIBE_PROVIDER` | Force `gemini` or `whisper` | whisper if installed, else Gemini |
| `PIPER_MODEL` | Piper `.onnx` path (if using Piper) | unset → stub when no Gemini |
| `PIPER_BIN` | Piper executable | `piper` |
| `OLLAMA_MODEL` | Ollama gloss model | `llama3.2` |
| `OLLAMA_URL` | Ollama base URL | `http://127.0.0.1:11434` |

## Import API

- `POST /api/lessons/text` — JSON `{"title","text"}` or `{"url"}` (title from page), or multipart with `title` + `file` (`.epub`)
- `POST /api/lessons/youtube` — JSON `{"url"}`
- `DELETE /api/lessons/{id}` — remove lesson, segments, tokens, and media file

## Production (Raspberry Pi + Cloudflare Tunnel)

Serve API, media, and the built UI from one process on **port 8001** (so 8000 can stay free):

```bash
# On the Pi (or build dist elsewhere and copy it)
cd frontend && npm ci && npm run build
cd ../backend && uv sync              # add --extra ml only if you want local Whisper

# Edit paths/User in deploy/comprehensible-input.service, then:
sudo cp deploy/comprehensible-input.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now comprehensible-input
```

Point Cloudflare Tunnel hostname `lang.ashwinvaidya.com` → `http://127.0.0.1:8001`.

## Tests

```bash
cd backend && uv run pytest -v
cd ../frontend && npm test
```

