from pathlib import Path
import wave

from ebooklib import epub
import pytest

from app.db import get_connection, init_schema
from app.main import stub_tts
from app.pipelines.text_import import extract_epub_text, import_text_lesson
from app.sentences import split_sentences


def _write_epub(path: Path, html: str) -> None:
    book = epub.EpubBook()
    book.set_identifier("test")
    book.set_title("Test")
    book.set_language("nl")
    chapter = epub.EpubHtml(title="Ch1", file_name="ch1.xhtml", lang="nl")
    chapter.content = f"<html><body>{html}</body></html>"
    book.add_item(chapter)
    book.toc = (chapter,)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", chapter]
    epub.write_epub(str(path), book)


def test_split_sentences():
    parts = split_sentences("De kat zit. Hij slaapt graag!")
    assert parts == ["De kat zit.", "Hij slaapt graag!"]


def fake_tts(texts, out_path):
    # 2s per line, no real audio file required for unit test — touch empty file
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
    lesson = conn.execute(
        "SELECT status, progress FROM lessons WHERE id=?", (lid,)
    ).fetchone()
    assert lesson["status"] == "ready"
    assert lesson["progress"] == 100
    segs = conn.execute(
        "SELECT text FROM segments WHERE lesson_id=? ORDER BY idx", (lid,)
    ).fetchall()
    assert [s["text"] for s in segs] == ["De kat zit.", "Hij slaapt."]
    n_tokens = conn.execute(
        "SELECT COUNT(*) c FROM tokens t JOIN segments s ON s.id=t.segment_id "
        "WHERE s.lesson_id=?",
        (lid,),
    ).fetchone()["c"]
    assert n_tokens > 0


def test_import_text_lesson_rejects_timing_mismatch(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    media = tmp_path / "media"
    media.mkdir()

    with pytest.raises(ValueError, match="zip\\(\\) argument"):
        import_text_lesson(
            conn,
            str(media),
            "Demo",
            "De kat zit. Hij slaapt.",
            tts_fn=lambda texts, out_path: [(0, 2000)],
        )


def test_post_text_lesson(client):
    response = client.post(
        "/api/lessons/text", json={"title": "Demo", "text": "De kat zit."}
    )
    assert response.status_code == 200
    lesson_id = response.json()["id"]
    detail = client.get(f"/api/lessons/{lesson_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "ready"
    assert len(detail.json()["segments"]) == 1


def test_post_text_lesson_rejects_malformed_json(client):
    response = client.post(
        "/api/lessons/text",
        content=b'{"title": "Demo",',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "invalid request body"


def test_extract_epub_text(tmp_path):
    path = tmp_path / "demo.epub"
    _write_epub(path, "<p>De kat zit.</p><p>Hij slaapt graag!</p>")
    text = extract_epub_text(path)
    assert "De kat zit." in text
    assert "Hij slaapt graag!" in text


def test_post_epub_lesson_rejects_corrupt_file(client):
    response = client.post(
        "/api/lessons/text",
        data={"title": "Broken"},
        files={"file": ("broken.epub", b"not an epub", "application/epub+zip")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "could not read epub"


def test_stub_tts_writes_readable_silent_wav(tmp_path):
    path = tmp_path / "silence.wav"
    timings = stub_tts(["Een.", "Twee."], str(path))

    with wave.open(str(path), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getframerate() == 22050
        assert wav.getnframes() / wav.getframerate() == 4
    assert timings == [(0, 2000), (2000, 4000)]


def test_post_epub_lesson(client, tmp_path):
    path = tmp_path / "demo.epub"
    _write_epub(path, "<p>De kat zit.</p>")
    with path.open("rb") as epub_file:
        response = client.post(
            "/api/lessons/text",
            data={"title": "Epub Demo"},
            files={"file": ("demo.epub", epub_file, "application/epub+zip")},
        )
    assert response.status_code == 200
    lesson_id = response.json()["id"]
    detail = client.get(f"/api/lessons/{lesson_id}")
    assert detail.status_code == 200
    assert detail.json()["source_type"] == "epub"
    assert detail.json()["status"] == "ready"
    assert len(detail.json()["segments"]) == 1
