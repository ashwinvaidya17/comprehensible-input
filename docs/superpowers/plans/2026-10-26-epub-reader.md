# EPUB Reader Implementation Plan

> **For agentic workers:** Implement task-by-task. Steps use checkbox syntax.

**Goal:** Rich EPUB reader with images, chapter nav, gloss + full TTS; no empty video stage for non-YouTube.

**Architecture:** Dual store (chapters HTML + existing segments/TTS). Sanitize EPUB XHTML, extract images to `media/lessons/{id}/`, return chapters on lesson GET. Reader branches on `source_type`.

**Tech Stack:** FastAPI, SQLite, ebooklib, BeautifulSoup, React.

## Global Constraints

- Dutch learning app; keep click-to-gloss and listen-along.
- Prefer EPUB metadata title over filename.
- No empty top video stage when `source_type != youtube`.
- YAGNI: no full EPUB CSS engine.

---

### Task 1: Schema + EPUB extract

**Files:** `backend/app/db.py`, `backend/app/pipelines/text_import.py`, tests

- [x] Add `chapters` table + `segments.chapter_id`
- [x] `extract_epub_book(path, out_dir) -> {title, chapters[{title,html}]}`
- [x] Tests for title metadata, image rewrite, sanitize

### Task 2: Import + API

**Files:** `backend/app/pipelines/text_import.py`, `backend/app/routers/lessons.py`

- [x] `import_epub_lesson(...)` → chapters + TTS segments
- [x] Multipart: optional title; metadata default
- [x] GET lesson includes `chapters`
- [x] DELETE cleans `media/lessons/{id}/` + chapters

### Task 3: Frontend

**Files:** `frontend/src/api.ts`, `Library.tsx`, `Reader.tsx`

- [x] Types for chapters; epub title optional in UI
- [x] Hide top stage unless YouTube; keep audio for TTS
- [x] EPUB: chapter picker + HTML render + word click + segment highlight

### Task 4: Verify

- [x] Backend pytest; frontend api tests; manual smoke if possible
