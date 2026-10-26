from collections.abc import Callable
from pathlib import Path
import re
import sqlite3
import tempfile
import urllib.parse

import ebooklib
import httpx
from bs4 import BeautifulSoup, NavigableString, Tag
from ebooklib import epub

from app.sentences import split_sentences
from app.tokenize import tokenize

_ALLOWED_TAGS = {
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "p",
    "div",
    "span",
    "br",
    "img",
    "em",
    "strong",
    "i",
    "b",
    "ul",
    "ol",
    "li",
    "blockquote",
    "section",
    "article",
    "figure",
    "figcaption",
}
_ALLOWED_ATTRS = {"src", "alt", "title", "class", "data-segment-id"}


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


def _epub_metadata_title(book: epub.EpubBook) -> str | None:
    metas = book.get_metadata("DC", "title")
    if not metas:
        return None
    title = (metas[0][0] or "").strip()
    return title or None


def _resolve_epub_item(book: epub.EpubBook, base_name: str, href: str):
    href = urllib.parse.unquote(href.split("#", 1)[0].split("?", 1)[0])
    if not href:
        return None
    base_dir = str(Path(base_name).parent).replace("\\", "/")
    if base_dir == ".":
        base_dir = ""
    joined = str(Path(base_dir) / href) if base_dir else href
    # Normalize .. segments without resolving outside
    parts: list[str] = []
    for part in joined.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    target = "/".join(parts)
    for item in book.get_items():
        name = item.get_name().replace("\\", "/")
        if name == target or name.endswith("/" + target) or Path(name).name == Path(target).name:
            if name == target or name.endswith(target):
                return item
    for item in book.get_items():
        if Path(item.get_name()).name == Path(target).name:
            return item
    return None


def _sanitize_chapter_html(
    raw_html: str,
    *,
    book: epub.EpubBook,
    doc_name: str,
    image_dir: Path,
    media_url_prefix: str,
    image_counter: list[int],
) -> tuple[str, str]:
    soup = BeautifulSoup(raw_html, "html.parser")
    body = soup.body or soup
    for tag in body.find_all(["script", "style", "noscript", "iframe", "object", "embed"]):
        tag.decompose()

    for tag in list(body.find_all(True)):
        if tag.name not in _ALLOWED_TAGS:
            tag.unwrap()
            continue
        attrs = dict(tag.attrs)
        tag.attrs = {}
        for key, val in attrs.items():
            if key not in _ALLOWED_ATTRS:
                continue
            if key == "class":
                tag["class"] = val
            elif key != "src":
                tag[key] = val

        if tag.name == "img":
            src = attrs.get("src")
            if not src or isinstance(src, list):
                tag.decompose()
                continue
            item = _resolve_epub_item(book, doc_name, str(src))
            if item is None:
                tag.decompose()
                continue
            image_counter[0] += 1
            ext = Path(item.get_name()).suffix.lower() or ".img"
            if ext not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
                mime = (item.media_type or "").lower()
                ext = {
                    "image/png": ".png",
                    "image/jpeg": ".jpg",
                    "image/gif": ".gif",
                    "image/webp": ".webp",
                    "image/svg+xml": ".svg",
                }.get(mime, ".bin")
            filename = f"img-{image_counter[0]}{ext}"
            image_dir.mkdir(parents=True, exist_ok=True)
            (image_dir / filename).write_bytes(item.get_content())
            tag["src"] = f"{media_url_prefix}/{filename}"
            if attrs.get("alt"):
                tag["alt"] = attrs["alt"] if isinstance(attrs["alt"], str) else ""

    # Drop empty leftover anchors etc. already unwrapped
    text = body.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    inner = "".join(str(child) for child in body.children)
    return inner.strip(), text


def extract_epub_book(path: str | Path, image_dir: str | Path) -> dict:
    """Return {title, chapters:[{title, html, text}]} with images under image_dir."""
    book = epub.read_epub(str(path))
    image_dir = Path(image_dir)
    image_dir.mkdir(parents=True, exist_ok=True)
    # URL path assumes image_dir ends with lessons/{id}
    parts = image_dir.parts
    try:
        li = parts.index("lessons")
        media_url_prefix = "/media/" + "/".join(parts[li:])
    except ValueError:
        media_url_prefix = "/media/" + image_dir.name

    title = _epub_metadata_title(book)
    chapters: list[dict] = []
    image_counter = [0]
    for item_id, _linear in book.spine:
        if item_id == "nav":
            continue
        item = book.get_item_with_id(item_id)
        if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        name = item.get_name()
        if name and "nav" in Path(name).name.lower():
            continue
        html, text = _sanitize_chapter_html(
            item.get_content().decode("utf-8", errors="ignore"),
            book=book,
            doc_name=name,
            image_dir=image_dir,
            media_url_prefix=media_url_prefix,
            image_counter=image_counter,
        )
        if not text and "<img" not in html:
            continue
        ch_title = None
        soup = BeautifulSoup(html, "html.parser")
        heading = soup.find(["h1", "h2", "h3"])
        if heading:
            ch_title = heading.get_text(" ", strip=True) or None
        chapters.append(
            {
                "title": ch_title or f"Hoofdstuk {len(chapters) + 1}",
                "html": html,
                "text": text,
            }
        )
    if not chapters:
        raise ValueError("empty epub")
    return {"title": title, "chapters": chapters}


def extract_epub_text(path: str | Path) -> str:
    # Backward-compatible plain-text extract (no images).
    with tempfile.TemporaryDirectory() as tmp:
        book = extract_epub_book(path, tmp)
        return "\n\n".join(ch["text"] for ch in book["chapters"] if ch["text"]).strip()


def _wrap_sentences_in_html(html: str, sentence_ids: list[tuple[int, str]]) -> str:
    """Wrap first occurrence of each sentence text in a data-segment-id span."""
    if not sentence_ids:
        return html
    soup = BeautifulSoup(html, "html.parser")
    remaining = list(sentence_ids)

    def visit(node: Tag) -> None:
        nonlocal remaining
        if not remaining:
            return
        for child in list(node.children):
            if not remaining:
                return
            if isinstance(child, Tag):
                if child.name == "img":
                    continue
                visit(child)
            elif isinstance(child, NavigableString):
                text = str(child)
                if not text.strip():
                    continue
                seg_id, sentence = remaining[0]
                idx = text.find(sentence)
                if idx < 0:
                    # try collapsed whitespace match on a shortened needle
                    continue
                before = text[:idx]
                match = text[idx : idx + len(sentence)]
                after = text[idx + len(sentence) :]
                span = soup.new_tag("span", attrs={"data-segment-id": str(seg_id)})
                span.string = match
                child.replace_with(before, span, after)
                remaining.pop(0)

    root = soup.body or soup
    if isinstance(root, Tag):
        visit(root)
    return str(soup)


TtsFn = Callable[[list[str], str], list[tuple[int, int]]]


def import_text_lesson(
    conn: sqlite3.Connection,
    media_dir: str,
    title: str,
    text: str,
    tts_fn: TtsFn,
    lesson_id: int | None = None,
    *,
    source_type: str = "text",
) -> int:
    sentences = split_sentences(text)
    if not sentences:
        raise ValueError("empty text")

    if lesson_id is None:
        cursor = conn.execute(
            "INSERT INTO lessons(title, source_type, status, progress) VALUES(?,?,?,?)",
            (title, source_type, "processing", 10),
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
            "INSERT INTO segments(lesson_id, idx, start_ms, end_ms, text, chapter_id) "
            "VALUES(?,?,?,?,?,NULL)",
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


def import_epub_lesson(
    conn: sqlite3.Connection,
    media_dir: str,
    epub_path: str | Path,
    tts_fn: TtsFn,
    *,
    lesson_id: int,
    title_override: str | None = None,
) -> int:
    image_dir = Path(media_dir) / "lessons" / str(lesson_id)
    if image_dir.exists():
        for f in image_dir.glob("*"):
            f.unlink(missing_ok=True)
    extracted = extract_epub_book(epub_path, image_dir)
    title = (title_override or "").strip() or extracted["title"] or Path(epub_path).stem
    conn.execute(
        "UPDATE lessons SET title=?, status=?, progress=?, error=NULL WHERE id=?",
        (title, "processing", 20, lesson_id),
    )
    conn.commit()

    # Clear prior chapter/segment rows if re-run
    conn.execute(
        "DELETE FROM tokens WHERE segment_id IN "
        "(SELECT id FROM segments WHERE lesson_id=?)",
        (lesson_id,),
    )
    conn.execute("DELETE FROM segments WHERE lesson_id=?", (lesson_id,))
    conn.execute("DELETE FROM chapters WHERE lesson_id=?", (lesson_id,))
    conn.commit()

    chapter_rows: list[tuple[int, dict, list[str]]] = []
    all_sentences: list[str] = []
    for idx, ch in enumerate(extracted["chapters"]):
        sentences = split_sentences(ch["text"]) if ch["text"] else []
        cursor = conn.execute(
            "INSERT INTO chapters(lesson_id, idx, title, html, text) VALUES(?,?,?,?,?)",
            (lesson_id, idx, ch["title"], ch["html"], ch["text"]),
        )
        chapter_id = cursor.lastrowid
        chapter_rows.append((chapter_id, ch, sentences))
        all_sentences.extend(sentences)
    conn.commit()

    if not all_sentences:
        raise ValueError("empty epub text")

    out = Path(media_dir) / f"lesson-{lesson_id}.wav"
    timings = tts_fn(all_sentences, str(out))
    conn.execute(
        "UPDATE lessons SET media_path=?, progress=? WHERE id=?",
        (str(out), 70, lesson_id),
    )
    conn.commit()

    seg_idx = 0
    timing_i = 0
    for chapter_id, ch, sentences in chapter_rows:
        wrapped_pairs: list[tuple[int, str]] = []
        for sentence in sentences:
            start_ms, end_ms = timings[timing_i]
            timing_i += 1
            cursor = conn.execute(
                "INSERT INTO segments(lesson_id, idx, start_ms, end_ms, text, chapter_id) "
                "VALUES(?,?,?,?,?,?)",
                (lesson_id, seg_idx, start_ms, end_ms, sentence, chapter_id),
            )
            segment_id = cursor.lastrowid
            wrapped_pairs.append((segment_id, sentence))
            for token_idx, (surface, key) in enumerate(tokenize(sentence)):
                conn.execute(
                    "INSERT INTO tokens(segment_id, idx, surface, key) VALUES(?,?,?,?)",
                    (segment_id, token_idx, surface, key),
                )
            seg_idx += 1
        html = _wrap_sentences_in_html(ch["html"], wrapped_pairs)
        conn.execute("UPDATE chapters SET html=? WHERE id=?", (html, chapter_id))

    conn.execute(
        "UPDATE lessons SET status=?, progress=? WHERE id=?",
        ("ready", 100, lesson_id),
    )
    conn.commit()
    return lesson_id
