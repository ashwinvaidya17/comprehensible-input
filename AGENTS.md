## Learned User Preferences

- Prefers a local web app (localhost) over a desktop shell for personal tools.
- For this LingQ-like app: Dutch first; YouTube plus text/epub imports only; word statuses unknown/learning/known with no SRS in v1.
- Prefers Gemini for context-aware glosses with editable saved notes; stick with Gemini (not OpenAI or Cursor API) for cloud AI; Ollama remains a local fallback.
- Prefers always running local Whisper for YouTube imports on desktop; on Raspberry Pi / light deploy, captions-only or Gemini STT is acceptable so Whisper stays optional.
- Wants TTS for text lessons in v1 (not text-only reader); prefer Gemini TTS (`gemini-3.8-flash-lite-tts`) when configured, Piper as local fallback.
- Approved a Python FastAPI + SQLite monolith over Node-everywhere or scripts-plus-static-UI.
- Always use `uv` (not pip) to create and manage the backend Python environment.
- Plans to host on a Raspberry Pi at `lang.ashwinvaidya.com` via Cloudflare Tunnel; open to lighter gloss backends there (Gemini remote API or dictionary) instead of on-device LLM.
- Wants lesson UI to link out to the original source URL when available.
- For EPUB (and other non-video) lessons: rich chapter HTML reader with images + click-to-gloss + full listen-along TTS; no empty top video stage (bottom transport only); chapter sidebar one chapter at a time; title from EPUB metadata, not filename.

## Learned Workspace Facts

- Personal comprehensible-input app modeled on LingQ: import content, timed transcript reader, click-to-gloss, global word status map.
- Target learning language for v1 is Dutch.
- Local stack: `backend/` FastAPI + SQLite (managed with uv); `frontend/` React + Vite + shadcn/ui; yt-dlp; optional faster-whisper; Gemini for gloss/TTS/STT when keyed; Ollama and Piper as fallbacks; API on :8001 (Vite proxies `/api` and `/media`), UI on :5173 in dev.
- Reader chrome: YouTube-like Layout C (center stage, right word panel + lesson list, bottom transport bar); omit the top video stage when there is no video.
- Word status tints: unknown blue, learning amber, known plain.
- v1 constraints: single user/no auth; global vocab across the library; line-level A/V sync (not word karaoke); surface-form vocab keys (stemming later).
- Design spec: `docs/superpowers/specs/2026-10-05-comprehensible-input-design.md`.
- Piper Dutch voice model expected at `models/nl_NL-ronnie-medium.onnx`.
- Curated Dutch content queue for imports: `docs/learning-list.md`.
- Production deploy: FastAPI serves `frontend/dist`; systemd unit on port 8001; Cloudflare Tunnel to `lang.ashwinvaidya.com`.
- Repo-root `.env` (gitignored; see `.env.example`) holds Gemini/TTS/transcribe config; YouTube STT falls back to `gemini-3.5-transcribe` (Flash audio fallback) when Whisper is missing.
