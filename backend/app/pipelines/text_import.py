from collections.abc import Callable
from pathlib import Path
import sqlite3

from app.sentences import split_sentences
from app.tokenize import tokenize

TtsFn = Callable[[list[str], str], list[tuple[int, int]]]


def import_text_lesson(
    conn: sqlite3.Connection,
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
        cursor = conn.execute(
            "INSERT INTO lessons(title, source_type, status, progress) VALUES(?,?,?,?)",
            (title, "text", "processing", 10),
        )
        lesson_id = cursor.lastrowid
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

    for idx, (sentence, (start_ms, end_ms)) in enumerate(zip(sentences, timings)):
        cursor = conn.execute(
            "INSERT INTO segments(lesson_id, idx, start_ms, end_ms, text) "
            "VALUES(?,?,?,?,?)",
            (lesson_id, idx, start_ms, end_ms, sentence),
        )
        segment_id = cursor.lastrowid
        for token_idx, (surface, key) in enumerate(tokenize(sentence)):
            conn.execute(
                "INSERT INTO tokens(segment_id, idx, surface, key) VALUES(?,?,?,?)",
                (segment_id, token_idx, surface, key),
            )

    conn.execute(
        "UPDATE lessons SET status=?, progress=? WHERE id=?",
        ("ready", 100, lesson_id),
    )
    conn.commit()
    return lesson_id
