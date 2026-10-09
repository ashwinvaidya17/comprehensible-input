from pathlib import Path

from app.db import get_connection, init_schema
from app.pipelines.youtube_import import import_youtube_lesson


URL = "https://youtu.be/dQw4w9WgXcQ"


def fake_download(url: str, out_dir: str) -> tuple[Path, str]:
    assert url == URL
    path = Path(out_dir) / "audio.wav"
    path.write_bytes(b"RIFF")
    return path, "Never Gonna Give You Up"


def fake_transcribe(path: str, language: str = "nl") -> list[dict]:
    assert path.endswith("audio.wav")
    assert language == "nl"
    return [
        {"start_ms": 0, "end_ms": 1500, "text": "De kat zit."},
        {"start_ms": 1500, "end_ms": 3000, "text": "Hij slaapt."},
    ]


def test_youtube_import(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    media = tmp_path / "media"
    media.mkdir()

    lesson_id = import_youtube_lesson(
        conn,
        str(media),
        URL,
        download_fn=fake_download,
        transcribe_fn=fake_transcribe,
    )

    lesson = conn.execute(
        "SELECT title, source_type, source_url, status, progress, media_path "
        "FROM lessons WHERE id=?",
        (lesson_id,),
    ).fetchone()
    assert dict(lesson) == {
        "title": "Never Gonna Give You Up",
        "source_type": "youtube",
        "source_url": URL,
        "status": "ready",
        "progress": 100,
        "media_path": str(media / "audio.wav"),
    }
    segments = conn.execute(
        "SELECT start_ms, end_ms, text FROM segments "
        "WHERE lesson_id=? ORDER BY idx",
        (lesson_id,),
    ).fetchall()
    assert [tuple(segment) for segment in segments] == [
        (0, 1500, "De kat zit."),
        (1500, 3000, "Hij slaapt."),
    ]
    token_count = conn.execute(
        "SELECT COUNT(*) FROM tokens t "
        "JOIN segments s ON s.id=t.segment_id WHERE s.lesson_id=?",
        (lesson_id,),
    ).fetchone()[0]
    assert token_count > 0


def test_youtube_import_records_error(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    media = tmp_path / "media"
    media.mkdir()

    def fail_download(url: str, out_dir: str) -> tuple[Path, str]:
        raise RuntimeError("download failed")

    lesson_id = import_youtube_lesson(
        conn,
        str(media),
        URL,
        download_fn=fail_download,
        transcribe_fn=fake_transcribe,
    )

    lesson = conn.execute(
        "SELECT status, error FROM lessons WHERE id=?", (lesson_id,)
    ).fetchone()
    assert tuple(lesson) == ("error", "download failed")


def test_post_youtube_lesson(client):
    client.app.state.youtube_download_fn = fake_download
    client.app.state.youtube_transcribe_fn = fake_transcribe

    response = client.post("/api/lessons/youtube", json={"url": URL})

    assert response.status_code == 200
    lesson_id = response.json()["id"]
    detail = client.get(f"/api/lessons/{lesson_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "ready"
    assert body["title"] == "Never Gonna Give You Up"
    assert len(body["segments"]) == 2
