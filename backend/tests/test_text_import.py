from pathlib import Path
import wave

from ebooklib import epub
import pytest

from app.db import get_connection, init_schema
from app.main import stub_tts
from app.pipelines.text_import import extract_epub_text, fetch_url_text, import_text_lesson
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


def test_split_sentences_drops_punctuation_only():
    parts = split_sentences("De kat zit. ; Hij slaapt.")
    # "; Hij slaapt." still has letters — keep it; lone ";" is dropped
    assert parts == ["De kat zit.", "; Hij slaapt."]
    assert split_sentences("De kat zit. ;") == ["De kat zit."]


def test_fetch_url_text(monkeypatch):
    class FakeResponse:
        text = (
            "<html><head><title>Nieuws artikel</title></head>"
            "<body><script>x</script><p>De kat zit.</p></body></html>"
        )

        def raise_for_status(self):
            return None

    monkeypatch.setattr(
        "app.pipelines.text_import.httpx.get",
        lambda *args, **kwargs: FakeResponse(),
    )
    assert fetch_url_text("https://example.com") == ("Nieuws artikel", "De kat zit.")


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


def test_post_text_lesson_from_url(client, monkeypatch):
    monkeypatch.setattr(
        "app.routers.lessons.fetch_url_text",
        lambda url: ("Titel van de site", "De hond rent. Hij speelt."),
    )
    response = client.post(
        "/api/lessons/text",
        json={"url": "https://example.com/artikel"},
    )
    assert response.status_code == 200
    lesson_id = response.json()["id"]
    detail = client.get(f"/api/lessons/{lesson_id}").json()
    assert detail["status"] == "ready"
    assert detail["title"] == "Titel van de site"
    assert detail["source_url"] == "https://example.com/artikel"
    assert len(detail["segments"]) == 2


def test_delete_lesson(client, tmp_path):
    response = client.post(
        "/api/lessons/text", json={"title": "Weg", "text": "De kat zit."}
    )
    lesson_id = response.json()["id"]
    media = Path(client.app.state.media_dir) / f"lesson-{lesson_id}.wav"
    assert media.exists()

    deleted = client.delete(f"/api/lessons/{lesson_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/lessons/{lesson_id}").status_code == 404
    assert not media.exists()


def test_patch_lesson_completed(client):
    response = client.post(
        "/api/lessons/text", json={"title": "Klaar", "text": "De kat zit."}
    )
    lesson_id = response.json()["id"]
    assert client.get(f"/api/lessons/{lesson_id}").json()["completed"] is False

    patched = client.patch(f"/api/lessons/{lesson_id}", json={"completed": True})
    assert patched.status_code == 200
    assert patched.json()["completed"] is True
    assert client.get(f"/api/lessons/{lesson_id}").json()["completed"] is True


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
            data={"title": ""},
            files={"file": ("demo.epub", epub_file, "application/epub+zip")},
        )
    assert response.status_code == 200
    lesson_id = response.json()["id"]
    detail = client.get(f"/api/lessons/{lesson_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["source_type"] == "epub"
    assert body["status"] == "ready"
    assert body["title"] == "Test"
    assert len(body["segments"]) == 1
    assert len(body["chapters"]) >= 1
    assert "De kat zit" in body["chapters"][0]["html"]


def test_get_lesson_attaches_tokens_for_all_segments(client):
    response = client.post(
        "/api/lessons/text",
        json={"title": "Meer", "text": "De kat zit. Hij slaapt."},
    )
    lesson_id = response.json()["id"]
    body = client.get(f"/api/lessons/{lesson_id}").json()
    assert len(body["segments"]) == 2
    assert [t["surface"] for t in body["segments"][0]["tokens"]] == ["De", "kat", "zit"]
    assert [t["surface"] for t in body["segments"][1]["tokens"]] == ["Hij", "slaapt"]
    assert body["segments"][0]["tokens"][0]["status"] == "unknown"
