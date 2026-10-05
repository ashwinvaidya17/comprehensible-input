# Comprehensible Input Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a local Dutch LingQ-like web app: import YouTube/text/epub, play line-synced audio, click words for Ollama glosses, mark unknown/learning/known.

**Architecture:** FastAPI + SQLite backend with in-process import jobs; React + Vite + shadcn frontend (YouTube-like shell). Whisper, yt-dlp, Piper, and Ollama are called via thin adapter modules so tests can stub them.

**Tech Stack:** Python 3.12+, FastAPI, uvicorn, sqlite3 (stdlib), faster-whisper, yt-dlp, httpx (Ollama), Piper CLI; React 19, Vite, TypeScript, Tailwind, shadcn/ui.

## Global Constraints

- Dutch only; single user; no auth
- Word statuses: `unknown` | `learning` | `known` only
- Vocab keys = lowercase surface forms stripped of surrounding punctuation
- Line-level sync only; one `media_path` per lesson + segment timestamps
- Always Whisper for YouTube; local TTS for text lessons
- No Redis/Celery; progress on `lessons` row
- Spec: `docs/superpowers/specs/2026-10-05-comprehensible-input-design.md`

---

## File map

| Path | Responsibility |
|------|----------------|
| `backend/pyproject.toml` | Backend deps + pytest |
| `backend/app/main.py` | FastAPI app, CORS, mount `/media`, include routers |
| `backend/app/db.py` | SQLite connect, schema init, path helpers |
| `backend/app/tokenize.py` | Split Dutch text into word tokens + keys |
| `backend/app/sentences.py` | Split text into sentence segments |
| `backend/app/models.py` | Pydantic request/response models |
| `backend/app/routers/lessons.py` | Lesson list/get/status/import endpoints |
| `backend/app/routers/words.py` | PATCH word, POST lookup |
| `backend/app/pipelines/text_import.py` | Text/epub → segments → TTS → tokens |
| `backend/app/pipelines/youtube_import.py` | yt-dlp → whisper → tokens |
| `backend/app/adapters/whisper.py` | Transcribe audio → list of timed segments |
| `backend/app/adapters/ytdlp.py` | Download YouTube audio path |
| `backend/app/adapters/tts.py` | Piper: texts → one wav + per-line timings |
| `backend/app/adapters/ollama.py` | Contextual gloss via local Ollama |
| `backend/tests/test_tokenize_words.py` | Spec self-check: tokenize + word round-trip |
| `backend/tests/test_api.py` | API tests with stubbed adapters |
| `frontend/` | Vite React TS app + shadcn |
| `frontend/src/pages/Library.tsx` | Lesson list + import form |
| `frontend/src/pages/Reader.tsx` | Layout C: stage, sidebar, player |
| `frontend/src/api.ts` | Fetch helpers |
| `media/` | Runtime audio (gitignored) |
| `README.md` | How to run locally |

---

### Task 1: Backend scaffold, schema, tokenize, word round-trip

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/__init__.py`
- Create: `backend/app/db.py`
- Create: `backend/app/tokenize.py`
- Create: `backend/tests/test_tokenize_words.py`
- Create: `backend/tests/conftest.py`

**Interfaces:**
- Produces: `normalize_key(surface: str) -> str`, `tokenize(text: str) -> list[tuple[str, str]]` (surface, key), `get_connection(db_path: str) -> sqlite3.Connection`, `init_schema(conn)`, `upsert_word(conn, key, status, gloss=None, note=None)`

- [ ] **Step 1: Create `backend/pyproject.toml`**

```toml
[project]
name = "comprehensible-input"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.32",
  "httpx>=0.27",
  "python-multipart>=0.0.12",
  "ebooklib>=0.18",
  "beautifulsoup4>=4.12",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]
ml = ["faster-whisper>=1.1", "yt-dlp>=2024.1"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 2: Write failing test**

```python
# backend/tests/test_tokenize_words.py
from app.db import get_connection, init_schema, upsert_word, get_word
from app.tokenize import tokenize, normalize_key


def test_normalize_and_tokenize_dutch():
    assert normalize_key("Zit!") == "zit"
    tokens = tokenize("De kat zit op de mat.")
    surfaces = [s for s, _ in tokens]
    keys = [k for _, k in tokens]
    assert surfaces == ["De", "kat", "zit", "op", "de", "mat"]
    assert keys == ["de", "kat", "zit", "op", "de", "mat"]


def test_word_status_roundtrip(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    upsert_word(conn, "zit", "known", gloss="sits")
    row = get_word(conn, "zit")
    assert row == {"key": "zit", "status": "known", "gloss": "sits", "note": None}
```

- [ ] **Step 3: Run test — expect fail**

```bash
cd backend && pip install -e ".[dev]" && pytest tests/test_tokenize_words.py -v
```

Expected: FAIL (modules missing)

- [ ] **Step 4: Implement `tokenize.py`**

```python
# backend/app/tokenize.py
import re

_WORD = re.compile(r"[A-Za-zÀ-öø-ÿÆæØøÅåÄäÖöÜü]+(?:'[A-Za-zÀ-öø-ÿ]+)?", re.UNICODE)


def normalize_key(surface: str) -> str:
    return surface.strip(".,!?;:\"'()[]").lower()


def tokenize(text: str) -> list[tuple[str, str]]:
    return [(m.group(0), normalize_key(m.group(0))) for m in _WORD.finditer(text)]
```

- [ ] **Step 5: Implement `db.py`**

```python
# backend/app/db.py
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_url TEXT,
  status TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  media_path TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS segments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lesson_id INTEGER NOT NULL REFERENCES lessons(id),
  idx INTEGER NOT NULL,
  start_ms INTEGER NOT NULL,
  end_ms INTEGER NOT NULL,
  text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  segment_id INTEGER NOT NULL REFERENCES segments(id),
  idx INTEGER NOT NULL,
  surface TEXT NOT NULL,
  key TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS words (
  key TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  gloss TEXT,
  note TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def upsert_word(
    conn: sqlite3.Connection,
    key: str,
    status: str,
    gloss: str | None = None,
    note: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO words(key, status, gloss, note, updated_at)
        VALUES(?, ?, ?, ?, datetime('now'))
        ON CONFLICT(key) DO UPDATE SET
          status=excluded.status,
          gloss=COALESCE(excluded.gloss, words.gloss),
          note=COALESCE(excluded.note, words.note),
          updated_at=datetime('now')
        """,
        (key, status, gloss, note),
    )
    conn.commit()


def get_word(conn: sqlite3.Connection, key: str) -> dict | None:
    row = conn.execute("SELECT key, status, gloss, note FROM words WHERE key=?", (key,)).fetchone()
    return dict(row) if row else None
```

- [ ] **Step 6: Run tests — expect pass**

```bash
cd backend && pytest tests/test_tokenize_words.py -v
```

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add backend/pyproject.toml backend/app backend/tests
git commit -m "feat: add tokenize, SQLite schema, word round-trip check"
```

---

### Task 2: FastAPI app shell + words API

**Files:**
- Create: `backend/app/main.py`
- Create: `backend/app/models.py`
- Create: `backend/app/routers/__init__.py`
- Create: `backend/app/routers/words.py`
- Create: `backend/tests/test_api_words.py`
- Create: `backend/tests/conftest.py`

**Interfaces:**
- Consumes: `upsert_word`, `get_word`, `init_schema`, `get_connection`
- Produces: `PATCH /api/words/{key}`, `POST /api/words/{key}/lookup` (lookup stubs Ollama until Task 6)

- [ ] **Step 1: Write failing API test**

```python
# backend/tests/conftest.py
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import init_schema, get_connection


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = str(tmp_path / "app.db")
    media = tmp_path / "media"
    media.mkdir()
    app = create_app(db_path=db, media_dir=str(media))
    init_schema(get_connection(db))
    return TestClient(app)


# backend/tests/test_api_words.py
def test_patch_word_status(client):
    r = client.patch("/api/words/zit", json={"status": "known", "gloss": "sits"})
    assert r.status_code == 200
    assert r.json()["status"] == "known"
    assert r.json()["gloss"] == "sits"
```

- [ ] **Step 2: Run — expect fail**

```bash
cd backend && pytest tests/test_api_words.py -v
```

- [ ] **Step 3: Implement app + words router**

```python
# backend/app/models.py
from pydantic import BaseModel, Field
from typing import Literal

WordStatus = Literal["unknown", "learning", "known"]


class WordPatch(BaseModel):
    status: WordStatus | None = None
    gloss: str | None = None
    note: str | None = None


class WordOut(BaseModel):
    key: str
    status: WordStatus
    gloss: str | None
    note: str | None
```

```python
# backend/app/routers/words.py
from fastapi import APIRouter, HTTPException, Request
from app.models import WordPatch, WordOut
from app.db import upsert_word, get_word

router = APIRouter(prefix="/api/words", tags=["words"])


@router.patch("/{key}", response_model=WordOut)
def patch_word(key: str, body: WordPatch, request: Request):
    conn = request.app.state.db
    existing = get_word(conn, key) or {"status": "unknown", "gloss": None, "note": None}
    status = body.status or existing["status"]
    gloss = body.gloss if body.gloss is not None else existing["gloss"]
    note = body.note if body.note is not None else existing["note"]
    upsert_word(conn, key, status, gloss=gloss, note=note)
    row = get_word(conn, key)
    return WordOut(**row)


@router.post("/{key}/lookup", response_model=WordOut)
def lookup_word(key: str, request: Request, surface: str = "", context: str = ""):
    """Stub until Task 6: if no gloss, set a placeholder and status learning."""
    conn = request.app.state.db
    existing = get_word(conn, key)
    if existing and existing.get("gloss"):
        return WordOut(**existing)
    gloss = f"(lookup pending) {surface or key}"
    upsert_word(conn, key, "learning", gloss=gloss)
    return WordOut(**get_word(conn, key))
```

```python
# backend/app/main.py
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.db import get_connection, init_schema
from app.routers import words


def create_app(db_path: str = "data/app.db", media_dir: str = "media") -> FastAPI:
    app = FastAPI(title="Comprehensible Input")
    Path(media_dir).mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    init_schema(conn)
    app.state.db = conn
    app.state.media_dir = media_dir
    app.state.db_path = db_path
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(words.router)
    app.mount("/media", StaticFiles(directory=media_dir), name="media")
    return app


app = create_app()
```

- [ ] **Step 4: Run tests — pass**

```bash
cd backend && pytest tests/test_api_words.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app backend/tests
git commit -m "feat: add FastAPI shell and words API"
```

---

### Task 3: Sentence split + text lesson import (no TTS yet)

**Files:**
- Create: `backend/app/sentences.py`
- Create: `backend/app/pipelines/__init__.py`
- Create: `backend/app/pipelines/text_import.py`
- Create: `backend/app/routers/lessons.py`
- Create: `backend/tests/test_text_import.py`
- Modify: `backend/app/main.py` (include lessons router)

**Interfaces:**
- Produces: `split_sentences(text: str) -> list[str]`, `import_text_lesson(conn, media_dir, title, text, tts_fn) -> int` lesson id
- `POST /api/lessons/text`, `GET /api/lessons`, `GET /api/lessons/{id}`, `GET /api/lessons/{id}/status`
- For this task, `tts_fn` returns silent timing: `(media_path, [(start_ms, end_ms), ...])` with ~2000ms per sentence (real Piper in Task 4)

- [ ] **Step 1: Write failing tests**

```python
# backend/tests/test_text_import.py
from app.sentences import split_sentences
from app.db import get_connection, init_schema
from app.pipelines.text_import import import_text_lesson


def test_split_sentences():
    parts = split_sentences("De kat zit. Hij slaapt graag!")
    assert parts == ["De kat zit.", "Hij slaapt graag!"]


def fake_tts(texts, out_path):
    # 2s per line, no real audio file required for unit test — touch empty file
    Path = __import__("pathlib").Path
    Path(out_path).write_bytes(b"")
    return [(i * 2000, (i + 1) * 2000) for i in range(len(texts))]


def test_import_text_lesson(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    media = tmp_path / "media"
    media.mkdir()
    lid = import_text_lesson(
        conn, str(media), "Demo", "De kat zit. Hij slaapt.", tts_fn=fake_tts
    )
    lesson = conn.execute("SELECT status, progress FROM lessons WHERE id=?", (lid,)).fetchone()
    assert lesson["status"] == "ready"
    assert lesson["progress"] == 100
    segs = conn.execute("SELECT text FROM segments WHERE lesson_id=? ORDER BY idx", (lid,)).fetchall()
    assert [s["text"] for s in segs] == ["De kat zit.", "Hij slaapt."]
    n_tokens = conn.execute(
        "SELECT COUNT(*) c FROM tokens t JOIN segments s ON s.id=t.segment_id WHERE s.lesson_id=?",
        (lid,),
    ).fetchone()["c"]
    assert n_tokens > 0


def test_post_text_lesson(client):
    r = client.post("/api/lessons/text", json={"title": "Demo", "text": "De kat zit."})
    assert r.status_code == 200
    lid = r.json()["id"]
    # poll until ready (sync in tests via dependency override — see Step 3)
    detail = client.get(f"/api/lessons/{lid}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "ready"
    assert len(detail.json()["segments"]) == 1
```

- [ ] **Step 2: Run — expect fail**

```bash
cd backend && pytest tests/test_text_import.py -v
```

- [ ] **Step 3: Implement sentences + pipeline + router**

```python
# backend/app/sentences.py
import re

_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    return [p.strip() for p in _SPLIT.split(text) if p.strip()]
```

```python
# backend/app/pipelines/text_import.py
from pathlib import Path
from collections.abc import Callable
from app.sentences import split_sentences
from app.tokenize import tokenize

TtsFn = Callable[[list[str], str], list[tuple[int, int]]]


def import_text_lesson(
    conn,
    media_dir: str,
    title: str,
    text: str,
    tts_fn: TtsFn,
    lesson_id: int | None = None,
) -> int:
    sentences = split_sentences(text)
    if not sentences:
        raise ValueError("empty text")
    if lesson_id is None:
        cur = conn.execute(
            "INSERT INTO lessons(title, source_type, status, progress) VALUES(?,?,?,?)",
            (title, "text", "processing", 10),
        )
        lesson_id = cur.lastrowid
        conn.commit()
    else:
        conn.execute(
            "UPDATE lessons SET status=?, progress=?, error=NULL WHERE id=?",
            ("processing", 10, lesson_id),
        )
        conn.commit()

    out = Path(media_dir) / f"lesson-{lesson_id}.wav"
    timings = tts_fn(sentences, str(out))
    conn.execute(
        "UPDATE lessons SET media_path=?, progress=? WHERE id=?",
        (str(out), 60, lesson_id),
    )
    conn.commit()

    for idx, (sent, (start_ms, end_ms)) in enumerate(zip(sentences, timings)):
        cur = conn.execute(
            "INSERT INTO segments(lesson_id, idx, start_ms, end_ms, text) VALUES(?,?,?,?,?)",
            (lesson_id, idx, start_ms, end_ms, sent),
        )
        seg_id = cur.lastrowid
        for t_idx, (surface, key) in enumerate(tokenize(sent)):
            conn.execute(
                "INSERT INTO tokens(segment_id, idx, surface, key) VALUES(?,?,?,?)",
                (seg_id, t_idx, surface, key),
            )
    conn.execute(
        "UPDATE lessons SET status=?, progress=? WHERE id=?",
        ("ready", 100, lesson_id),
    )
    conn.commit()
    return lesson_id
```

For API: create lesson row immediately, run `import_text_lesson` in a BackgroundTask **or** synchronously when `app.state.sync_jobs` is True (set True in TestClient fixture). Default silent TTS stub until Task 4 wires Piper:

```python
def stub_tts(texts, out_path):
    Path(out_path).write_bytes(b"RIFF")  # tiny placeholder
    return [(i * 2000, (i + 1) * 2000) for i in range(len(texts))]
```

Lesson GET must join segments, tokens, and resolve word status via LEFT JOIN on `words` (missing ⇒ `unknown`).

- [ ] **Step 4: Wire router in `main.py`, fix conftest `sync_jobs=True` + stub TTS**

- [ ] **Step 5: Run tests — pass**

```bash
cd backend && pytest tests/test_text_import.py tests/test_api_words.py -v
```

- [ ] **Step 6: Commit**

```bash
git add backend/
git commit -m "feat: text lesson import with sentence split and tokens"
```

---

### Task 4: Piper TTS adapter

**Files:**
- Create: `backend/app/adapters/__init__.py`
- Create: `backend/app/adapters/tts.py`
- Create: `backend/tests/test_tts.py`
- Modify: `backend/app/main.py` (use real `synthesize` when `PIPER_MODEL` set, else stub)

**Interfaces:**
- Produces: `synthesize(texts: list[str], out_path: str, *, piper_bin: str, model_path: str) -> list[tuple[int, int]]`
- Implementation: for each text, run Piper to a temp wav, measure duration via `wave` module, concatenate wavs into `out_path`, return cumulative timings

- [ ] **Step 1: Write unit test with fake piper script**

```python
# backend/tests/test_tts.py
import wave, struct
from pathlib import Path
from app.adapters.tts import synthesize


def make_fake_piper(bin_path: Path):
    # writes 0.1s silent mono 22050Hz wav to stdout path arg — keep simple:
    # piper CLI: piper --model M --output_file O < input
    bin_path.write_text(
        "#!/bin/sh\n"
        "out=''\n"
        "while [ $# -gt 0 ]; do\n"
        "  if [ \"$1\" = '--output_file' ]; then out=$2; shift; fi\n"
        "  shift\n"
        "done\n"
        "python3 - <<'PY' \"$out\"\n"
        "import sys, wave, struct\n"
        "p=sys.argv[1]\n"
        "with wave.open(p,'w') as w:\n"
        "  w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)\n"
        "  w.writeframes(struct.pack('<'+('h'*2205), *([0]*2205)))\n"
        "PY\n"
    )
    bin_path.chmod(0o755)


def test_synthesize_timings(tmp_path):
    piper = tmp_path / "piper"
    make_fake_piper(piper)
    model = tmp_path / "model.onnx"
    model.write_text("x")
    out = tmp_path / "out.wav"
    timings = synthesize(
        ["Een.", "Twee."], str(out), piper_bin=str(piper), model_path=str(model)
    )
    assert out.exists()
    assert len(timings) == 2
    assert timings[0][0] == 0
    assert timings[0][1] > 0
    assert timings[1][0] == timings[0][1]
```

- [ ] **Step 2: Implement `tts.py`**

```python
# backend/app/adapters/tts.py
import subprocess
import tempfile
import wave
from pathlib import Path


def _wav_duration_ms(path: str) -> int:
    with wave.open(path, "rb") as w:
        frames = w.getnframes()
        rate = w.getframerate()
        return int(frames / rate * 1000)


def _run_piper(text: str, out_wav: str, piper_bin: str, model_path: str) -> None:
    subprocess.run(
        [piper_bin, "--model", model_path, "--output_file", out_wav],
        input=text.encode("utf-8"),
        check=True,
    )


def _concat_wavs(paths: list[str], out_path: str) -> None:
    with wave.open(paths[0], "rb") as first:
        params = first.getparams()
        frames = [first.readframes(first.getnframes())]
    for p in paths[1:]:
        with wave.open(p, "rb") as w:
            frames.append(w.readframes(w.getnframes()))
    with wave.open(out_path, "wb") as out:
        out.setparams(params)
        for f in frames:
            out.writeframes(f)


def synthesize(
    texts: list[str],
    out_path: str,
    *,
    piper_bin: str,
    model_path: str,
) -> list[tuple[int, int]]:
    tmp_dir = Path(tempfile.mkdtemp())
    part_paths: list[str] = []
    timings: list[tuple[int, int]] = []
    cursor = 0
    for i, text in enumerate(texts):
        part = str(tmp_dir / f"part-{i}.wav")
        _run_piper(text, part, piper_bin, model_path)
        dur = _wav_duration_ms(part)
        timings.append((cursor, cursor + dur))
        cursor += dur
        part_paths.append(part)
    _concat_wavs(part_paths, out_path)
    return timings
```

- [ ] **Step 3: Run tests — pass**

```bash
cd backend && pytest tests/test_tts.py -v
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/adapters/tts.py backend/tests/test_tts.py backend/app/main.py
git commit -m "feat: add Piper TTS adapter with wav concat timings"
```

---

### Task 5: YouTube import (yt-dlp + Whisper) with stubs

**Files:**
- Create: `backend/app/adapters/ytdlp.py`
- Create: `backend/app/adapters/whisper.py`
- Create: `backend/app/pipelines/youtube_import.py`
- Create: `backend/tests/test_youtube_import.py`
- Modify: `backend/app/routers/lessons.py` (`POST /api/lessons/youtube`)

**Interfaces:**
- `download_audio(url: str, out_dir: str) -> Path`
- `transcribe(audio_path: str, language: str = "nl") -> list[dict]` with keys `start_ms`, `end_ms`, `text`
- `import_youtube_lesson(conn, media_dir, url, *, download_fn, transcribe_fn) -> int`

- [ ] **Step 1: Failing test with fake download/transcribe**

```python
def test_youtube_import(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    media = tmp_path / "media"
    media.mkdir()

    def download(url, out_dir):
        p = Path(out_dir) / "audio.wav"
        p.write_bytes(b"RIFF")
        return p

    def transcribe(path, language="nl"):
        return [
            {"start_ms": 0, "end_ms": 1500, "text": "De kat zit."},
            {"start_ms": 1500, "end_ms": 3000, "text": "Hij slaapt."},
        ]

    lid = import_youtube_lesson(
        conn, str(media), "https://youtu.be/dQw4w9WgXcQ",
        download_fn=download, transcribe_fn=transcribe,
    )
    assert conn.execute("SELECT status FROM lessons WHERE id=?", (lid,)).fetchone()["status"] == "ready"
```

- [ ] **Step 2: Implement pipeline + real adapters wrapping yt-dlp / faster-whisper (used in prod; tests inject fakes)**

- [ ] **Step 3: On failure, set `status=error` and `error=str(e)` — add test**

- [ ] **Step 4: Commit**

```bash
git commit -m "feat: YouTube import pipeline via yt-dlp and Whisper"
```

---

### Task 6: Ollama contextual gloss

**Files:**
- Create: `backend/app/adapters/ollama.py`
- Modify: `backend/app/routers/words.py` (real lookup)
- Create: `backend/tests/test_ollama_lookup.py`

**Interfaces:**
- `gloss_word(surface: str, context: str, *, base_url: str = "http://127.0.0.1:11434", model: str = "llama3.2") -> str`
- Lookup body: `{ "surface": "...", "context": "prev. current. next." }`

- [ ] **Step 1: Write failing test with httpx mock**

```python
# backend/tests/test_ollama_lookup.py
import httpx
from app.adapters.ollama import gloss_word


def test_gloss_word_parses_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "sits / is sitting"}})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="http://ollama.test") as client:
        g = gloss_word("zit", "De kat zit op de mat.", client=client, model="llama3.2")
    assert "sit" in g.lower()
```

- [ ] **Step 2: Implement adapter**

```python
# backend/app/adapters/ollama.py
import httpx

PROMPT = """You are a Dutch-English dictionary. Given a Dutch word and its sentence context,
reply with ONLY a short English gloss (a few words). No quotes, no explanation.

Word: {surface}
Context: {context}
Gloss:"""


def gloss_word(
    surface: str,
    context: str,
    *,
    client: httpx.Client | None = None,
    base_url: str = "http://127.0.0.1:11434",
    model: str = "llama3.2",
) -> str:
    own = client is None
    client = client or httpx.Client(base_url=base_url, timeout=60.0)
    try:
        r = client.post(
            "/api/chat",
            json={
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "user", "content": PROMPT.format(surface=surface, context=context)}
                ],
            },
        )
        r.raise_for_status()
        return r.json()["message"]["content"].strip()
    finally:
        if own:
            client.close()
```

Wire `POST /api/words/{key}/lookup` to accept JSON `{surface, context}`, call `gloss_word`, `upsert_word(..., status="learning", gloss=...)`.

- [ ] **Step 3: Run tests — pass; commit**

```bash
cd backend && pytest tests/test_ollama_lookup.py -v
git add backend/app/adapters/ollama.py backend/app/routers/words.py backend/tests/test_ollama_lookup.py
git commit -m "feat: Ollama contextual word gloss lookup"
```

---

### Task 7: Frontend scaffold + Layout C shell

**Files:**
- Create: `frontend/` via `npm create vite@latest frontend -- --template react-ts`
- Add Tailwind + shadcn (button, scroll-area, sidebar patterns)
- Create: `frontend/src/pages/Library.tsx`, `Reader.tsx`, `frontend/src/api.ts`, `frontend/src/App.tsx`

**Interfaces:**
- Consumes REST from Task 2–5
- Layout C: center stage + transcript, right word panel + lesson list, bottom player

- [ ] **Step 1: Scaffold Vite app, install deps, init shadcn**

```bash
cd frontend && npm create vite@latest . -- --template react-ts
npm i && npx shadcn@latest init -y
npx shadcn@latest add button scroll-area separator slider
```

- [ ] **Step 2: Build static Layout C with hard-coded Dutch sample (no API yet) — verify `npm run dev` shows shell**

- [ ] **Step 3: Commit**

```bash
git commit -m "feat: scaffold React reader shell (Layout C)"
```

---

### Task 8: Wire frontend to API (library, import, reader, player)

**Files:**
- Modify: `frontend/src/api.ts`, `Library.tsx`, `Reader.tsx`
- Modify: `backend/app/main.py` if needed for CORS / proxy

- [ ] **Step 1: `api.ts` helpers for list/get/status/import/patch/lookup**

- [ ] **Step 2: Library — list lessons; form for YouTube URL and text paste; poll status until ready; navigate to reader**

- [ ] **Step 3: Reader — fetch lesson; render tokens with status colors; click word → panel + lookup; HTML5 audio with `timeupdate` → current segment; click line → seek; bottom transport**

Word colors (CSS variables):
- unknown: blue-ish tint
- learning: amber tint  
- known: no tint

- [ ] **Step 4: Manual smoke: run uvicorn + vite, import short Dutch text, play, mark a word known**

- [ ] **Step 5: Commit**

```bash
git commit -m "feat: wire library and reader to backend API"
```

---

### Task 9: Epub upload + README

**Files:**
- Modify: `backend/app/pipelines/text_import.py` (epub extract via ebooklib + bs4)
- Modify: `backend/app/routers/lessons.py` (multipart upload)
- Create: `README.md`

- [ ] **Step 1: `extract_epub_text(path) -> str`; POST `/api/lessons/text` accepts file or JSON**

- [ ] **Step 2: README — install Whisper/Piper/Ollama, `uvicorn`, `npm run dev`, env vars (`PIPER_BIN`, `PIPER_MODEL`, `OLLAMA_MODEL`)**

- [ ] **Step 3: Commit**

```bash
git commit -m "feat: epub import and local run README"
```

---

## Self-review checklist

| Spec item | Task |
|-----------|------|
| FastAPI + SQLite + React/shadcn | 1, 2, 7 |
| Schema lessons/segments/tokens/words | 1 |
| Tokenize + word round-trip | 1 |
| Words PATCH + lookup | 2, 6 |
| Text import + TTS timings | 3, 4 |
| YouTube yt-dlp + Whisper | 5 |
| Ollama contextual gloss | 6 |
| Layout C reader + player | 7, 8 |
| Epub | 9 |
| Errors on lesson row | 5 |
| `/media` static | 2 |
| No SRS/auth/stemming | respected |

---

## Execution handoff

Plan complete and saved to `docs/superpowers/plans/2026-10-05-comprehensible-input.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration  

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with checkpoints  

Which approach?
