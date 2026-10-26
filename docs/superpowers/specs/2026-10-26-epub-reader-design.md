# EPUB reader with images — design

**Date:** 2026-10-26

## Goal

EPUB lessons keep click-to-gloss and full listen-along TTS, but render as a chapter HTML reader with inline images. Non-YouTube lessons no longer show an empty top video stage.

## Decisions

- Dual store: sanitized chapter HTML + images on disk; existing sentence segments/tokens/TTS for sync and glosses.
- Chapter sidebar: one chapter at a time.
- Title from EPUB `dc:title` metadata; optional form title overrides; filename only as last resort.
- Layout: reading column is main stage; bottom transport only (no fake video player for text/EPUB).

## Data

- Table `chapters(id, lesson_id, idx, title, html)`.
- `segments.chapter_id` nullable FK (set for EPUB).
- Images under `media/lessons/{lesson_id}/…`; `src` rewritten to `/media/lessons/{id}/…`.

## Import

1. Parse spine → chapters; extract/save images; sanitize HTML.
2. Per chapter, extract text → sentences; run TTS in book order; write segments/tokens with `chapter_id`.
3. Embed `data-segment-id` on sentence wrappers in chapter HTML when feasible; otherwise client matches segment text.

## UI

- YouTube: unchanged (top player + transcript).
- Text: reading column of sentence tokens; hidden `<audio>`; bottom bar.
- EPUB: chapter list + HTML body (images); word clicks → gloss; audio highlight/scroll to active sentence; bottom bar.

## Out of scope

Book CSS themes, page-flip pagination, dual learn/read modes, auto-migrate old text-only EPUB lessons.
