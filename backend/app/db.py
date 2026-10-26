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
  completed INTEGER NOT NULL DEFAULT 0,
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
CREATE TABLE IF NOT EXISTS chapters (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lesson_id INTEGER NOT NULL REFERENCES lessons(id),
  idx INTEGER NOT NULL,
  title TEXT NOT NULL,
  html TEXT NOT NULL,
  text TEXT NOT NULL DEFAULT ''
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI runs sync routes in a threadpool. Prefer a
    # fresh connection per long read (see get_lesson); don't share one conn across threads.
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(lessons)")}
    if "completed" not in cols:
        conn.execute(
            "ALTER TABLE lessons ADD COLUMN completed INTEGER NOT NULL DEFAULT 0"
        )
    seg_cols = {row[1] for row in conn.execute("PRAGMA table_info(segments)")}
    if "chapter_id" not in seg_cols:
        conn.execute("ALTER TABLE segments ADD COLUMN chapter_id INTEGER")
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
