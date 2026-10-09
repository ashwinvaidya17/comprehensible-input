from collections.abc import Callable
from pathlib import Path
import sqlite3

from app.tokenize import tokenize

DownloadFn = Callable[[str, str], tuple[Path, str]]
TranscribeFn = Callable[[str, str], list[dict]]


def import_youtube_lesson(
    conn: sqlite3.Connection,
    media_dir: str,
    url: str,
    *,
    download_fn: DownloadFn,
    transcribe_fn: TranscribeFn,
    lesson_id: int | None = None,
) -> int:
    if lesson_id is None:
        cursor = conn.execute(
            "INSERT INTO lessons(title, source_type, source_url, status, progress) "
            "VALUES(?,?,?,?,?)",
            (url, "youtube", url, "processing", 10),
        )
        lesson_id = cursor.lastrowid
    else:
        conn.execute(
            "UPDATE lessons SET status=?, progress=?, error=NULL WHERE id=?",
            ("processing", 10, lesson_id),
        )
    conn.commit()

    try:
        audio_path, title = download_fn(url, media_dir)
        conn.execute(
            "UPDATE lessons SET title=?, media_path=?, progress=? WHERE id=?",
            (title, str(audio_path), 50, lesson_id),
        )
        conn.commit()

        segments = transcribe_fn(str(audio_path), "nl")
        for idx, segment in enumerate(segments):
            cursor = conn.execute(
                "INSERT INTO segments(lesson_id, idx, start_ms, end_ms, text) "
                "VALUES(?,?,?,?,?)",
                (
                    lesson_id,
                    idx,
                    segment["start_ms"],
                    segment["end_ms"],
                    segment["text"],
                ),
            )
            segment_id = cursor.lastrowid
            for token_idx, (surface, key) in enumerate(tokenize(segment["text"])):
                conn.execute(
                    "INSERT INTO tokens(segment_id, idx, surface, key) VALUES(?,?,?,?)",
                    (segment_id, token_idx, surface, key),
                )

        conn.execute(
            "UPDATE lessons SET status=?, progress=? WHERE id=?",
            ("ready", 100, lesson_id),
        )
        conn.commit()
    except Exception as exc:
        conn.execute(
            "UPDATE lessons SET status=?, error=? WHERE id=?",
            ("error", str(exc), lesson_id),
        )
        conn.commit()

    return lesson_id
