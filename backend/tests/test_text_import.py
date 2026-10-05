from pathlib import Path

from app.db import get_connection, init_schema
from app.pipelines.text_import import import_text_lesson
from app.sentences import split_sentences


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
