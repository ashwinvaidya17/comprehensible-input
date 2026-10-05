# Comprehensible Input — Design Spec

**Date:** 2026-10-05  
**Status:** Approved for planning  
**Goal:** Personal LingQ-like local web app for Dutch: import YouTube or text/epub, play with line-synced transcript, click words for contextual glosses, mark known/learning.

## Problem

Learn Dutch from real content (YouTube, articles, epubs) with a simple interactive reader: color-coded words, click-for-meaning, audio/video that advances the transcript line by line — all local (Whisper, Ollama, TTS), no cloud accounts.

## Constraints (v1)

- Local web app only (localhost); no desktop shell
- Dutch only
- Imports: YouTube URL, pasted text, `.txt` / `.epub`
- Word statuses: `unknown` | `learning` | `known` — no SRS
- Always local Whisper for YouTube (no caption path)
- Local TTS for text lessons
- Single user, no auth
- Line-level A/V sync (not word karaoke)
- Vocab keys = normalized surface forms (stemming later)
- Global word map across the whole library

## Architecture

Python FastAPI monolith + SQLite + React (Vite) + shadcn/ui frontend.

```
Browser (React + shadcn, YouTube-like shell)
        │ HTTP
        ▼
FastAPI ── SQLite (lessons, segments, tokens, words)
   │
   ├── media/              (audio files)
   ├── yt-dlp              (YouTube → audio)
   ├── faster-whisper      (audio → timed segments)
   ├── Ollama              (contextual NL→EN gloss)
   └── Piper (or similar)  (text → audio for TTS lessons)
```

External tools are subprocess/HTTP dependents, not embedded libraries where a CLI is simpler.

## UI

**Layout C (YouTube-like)**

- Center: video/cover + scrolling transcript with current-line highlight and word tints
- Right sidebar: word panel (surface, gloss, edit, status buttons) above lesson list
- Bottom: sticky transport bar (play/pause, seek, time)

**Word colors:** unknown tinted; learning distinct tint; known plain.

**Interactions**

- Playback drives current segment from `start_ms` / `end_ms`
- Click word → show panel; Ollama gloss with ±1 sentence context if no cached gloss; optional pause (toggle)
- Click line → seek media to that timestamp
- Library: list lessons + import (YouTube URL or text/epub upload)

Use [shadcn/ui blocks](https://ui.shadcn.com/blocks) for sidebar/player chrome where they fit; FastAPI remains the API.

## Data model

### `lessons`

| Column | Notes |
|--------|--------|
| `id` | PK |
| `title` | |
| `source_type` | `youtube` \| `text` \| `epub` |
| `source_url` | nullable |
| `status` | `pending` \| `processing` \| `ready` \| `error` |
| `progress` | integer 0–100 for UI polling |
| `error` | nullable message |
| `media_path` | nullable path to primary audio |
| `created_at` | |

### `segments`

| Column | Notes |
|--------|--------|
| `id` | PK |
| `lesson_id` | FK |
| `idx` | order |
| `start_ms`, `end_ms` | timing for sync |
| `text` | line text |

All lessons use one `media_path` on the lesson plus segment timestamps (YouTube and TTS). No per-segment audio files in v1.

### `tokens`

| Column | Notes |
|--------|--------|
| `id` | PK |
| `segment_id` | FK |
| `idx` | order in segment |
| `surface` | as displayed |
| `key` | normalized form joining to `words` |

### `words` (global)

| Column | Notes |
|--------|--------|
| `key` | PK |
| `status` | `unknown` \| `learning` \| `known` |
| `gloss` | editable; may be empty until lookup |
| `note` | nullable |
| `updated_at` | |

**Defaults:** missing `words` row ⇒ UI treats as `unknown`. Marking known/learning upserts. Lookup upserts `learning` and stores gloss.

No separate job queue table; progress lives on `lessons`.

## Pipelines

### YouTube

1. `POST` URL → create lesson (`processing`)
2. `yt-dlp` → audio under `media/`
3. `faster-whisper` (Dutch) → segments
4. Tokenize → `tokens`
5. `ready` (or `error` with message)

### Text / epub

1. Paste or upload → create lesson
2. Extract text; split into sentences → segments
3. Piper (Dutch) TTS → one concatenated audio file; write segment `start_ms` / `end_ms`
4. Tokenize → `ready`

### Gloss

On word click: if `gloss` empty → Ollama with current sentence ±1 → cache on `words`; user may edit.

### Jobs

In-process FastAPI background tasks. UI polls `GET /api/lessons/{id}/status`. No Redis/Celery.

## API

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/lessons` | List |
| `POST` | `/api/lessons/youtube` | Start YouTube import |
| `POST` | `/api/lessons/text` | Start text/epub import |
| `GET` | `/api/lessons/{id}` | Lesson + segments + tokens + resolved statuses |
| `GET` | `/api/lessons/{id}/status` | Import progress |
| `PATCH` | `/api/words/{key}` | Update status / gloss / note |
| `POST` | `/api/words/{key}/lookup` | Ollama gloss if missing |
| — | `/media/...` | Serve audio files |

## Error handling

- Import failures: lesson `status=error` + message; process stays up
- Whisper/Ollama/TTS unavailable: clear UI message; already-ready lessons still play
- Invalid URL / empty body: `400` with plain text reason

## Out of scope (v1)

Auth, multi-user, cloud sync, SRS/flashcards, Netflix, browser extension, word-level karaoke, Dutch stemming, mobile app, caption-based YouTube import.

## Verification

One small self-check (script or tiny test): tokenize a Dutch sentence, upsert a word status in SQLite, assert round-trip. No heavy test framework required for v1.

## Repo layout (intended)

```
backend/          FastAPI app, DB, pipelines
frontend/         React + Vite + shadcn
media/            local audio (gitignored)
docs/superpowers/specs/  this document
```

## Decisions log

| Decision | Choice |
|----------|--------|
| Shell | Local web (B) |
| Language | Dutch |
| Word UX | Minimal statuses, no SRS (A) |
| Gloss | Ollama + context + editable (C) |
| YouTube text | Always Whisper (A) |
| Text audio | Local TTS in v1 (B) |
| Stack | FastAPI + SQLite monolith |
| UI layout | C — center stage, right word/list, bottom player |
| UI kit | React + Vite + shadcn/ui blocks |
