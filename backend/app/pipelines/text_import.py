from collections.abc import Callable
from pathlib import Path
import sqlite3

import ebooklib
import httpx
from bs4 import BeautifulSoup
from ebooklib import epub

from app.sentences import split_sentences
from app.tokenize import tokenize


def fetch_url_text(url: str) -> tuple[str, str]:
    # ponytail: whole-page text dump; article extractors if noise becomes a problem
    response = httpx.get(url, follow_redirects=True, timeout=30.0)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    og = soup.find("meta", attrs={"property": "og:title"})
    og_title = (og.get("content") or "").strip() if og else ""
    page_title = (soup.title.get_text(strip=True) if soup.title else "") or og_title
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "title"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    if not text:
        raise ValueError("empty page")
    return page_title or url, text


def extract_epub_text(path: str | Path) -> str:
    book = epub.read_epub(str(path))
    parts: list[str] = []
    for item_id, _linear in book.spine:
        if item_id == "nav":
            continue
        item = book.get_item_with_id(item_id)
        if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        text = BeautifulSoup(item.get_content(), "html.parser").get_text(
            separator=" ", strip=True
        )
        if text:
            parts.append(text)
    result = "\n\n".join(parts).strip()
    if not result:
        raise ValueError("empty epub")
    return result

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

    for idx, (sentence, (start_ms, end_ms)) in enumerate(
        zip(sentences, timings, strict=True)
    ):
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
