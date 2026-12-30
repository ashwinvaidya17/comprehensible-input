## Learned User Preferences

- Prefers a local web app (localhost) over a desktop shell for personal tools.
- For this LingQ-like app: Dutch first; YouTube plus text/epub imports only; word statuses unknown/learning/known with no SRS in v1.
- Wants Ollama glosses that use surrounding sentence context, with editable saved notes.
- Prefers always running local Whisper for YouTube imports rather than relying on captions.
- Wants local TTS for text lessons in v1 (not text-only reader).
- Approved a Python FastAPI + SQLite monolith over Node-everywhere or scripts-plus-static-UI.
- Always use `uv` (not pip) to create and manage the backend Python environment.
- Wants lesson UI to link out to the original source URL when available.
- For EPUB (and other non-video) lessons: rich chapter HTML reader with images + click-to-gloss + full listen-along TTS; no empty top video stage (bottom transport only); chapter sidebar one chapter at a time; title from EPUB metadata, not filename.

## Learned Workspace Facts

- Personal comprehensible-input app modeled on LingQ: import content, timed transcript reader, click-to-gloss, global word status map.
- Target learning language for v1 is Dutch.
- Local stack: `backend/` FastAPI + SQLite (managed with uv); `frontend/` React + Vite + shadcn/ui; yt-dlp, faster-whisper, Ollama, Piper (or stub) TTS; API on :8000, UI on :5173.
- Reader chrome: YouTube-like Layout C (center stage, right word panel + lesson list, bottom transport bar); omit the top video stage when there is no video.
- Word status tints: unknown blue, learning amber, known plain.
- v1 constraints: single user/no auth; global vocab across the library; line-level A/V sync (not word karaoke); surface-form vocab keys (stemming later).
- Design spec: `docs/superpowers/specs/2026-10-05-comprehensible-input-design.md`.
