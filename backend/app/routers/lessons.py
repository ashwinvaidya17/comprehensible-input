import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ValidationError

from app.db import get_connection
from app.pipelines.text_import import (
    extract_epub_book,
    fetch_url_text,
    import_epub_lesson,
    import_text_lesson,
)
from app.pipelines.youtube_import import import_youtube_lesson

router = APIRouter(prefix="/api/lessons", tags=["lessons"])


class TextLessonIn(BaseModel):
    title: str | None = None
    text: str | None = None
    url: str | None = None


class YouTubeLessonIn(BaseModel):
    url: str


class LessonPatch(BaseModel):
    completed: bool


_LESSON_COLS = (
    "id, title, source_type, source_url, status, progress, error, "
    "media_path, completed, created_at"
)


def _lesson_dict(row) -> dict:
    data = dict(row)
    data["completed"] = bool(data.get("completed", 0))
    return data


def _run_import(request: Request, lesson_id: int, title: str, text: str) -> None:
    conn = get_connection(request.app.state.db_path)
    try:
        import_text_lesson(
            conn,
            request.app.state.media_dir,
            title,
            text,
            request.app.state.tts_fn,
            lesson_id=lesson_id,
        )
    except Exception as exc:
        conn.execute(
            "UPDATE lessons SET status=?, error=? WHERE id=?",
            ("error", str(exc), lesson_id),
        )
        conn.commit()
    finally:
        conn.close()


def _run_epub_import(
    request: Request, lesson_id: int, epub_path: str, title_override: str | None
) -> None:
    conn = get_connection(request.app.state.db_path)
    try:
        import_epub_lesson(
            conn,
            request.app.state.media_dir,
            epub_path,
            request.app.state.tts_fn,
            lesson_id=lesson_id,
            title_override=title_override,
        )
    except Exception as exc:
        conn.execute(
            "UPDATE lessons SET status=?, error=? WHERE id=?",
            ("error", str(exc), lesson_id),
        )
        conn.commit()
    finally:
        conn.close()
        Path(epub_path).unlink(missing_ok=True)


def _run_youtube_import(request: Request, lesson_id: int, url: str) -> None:
    conn = get_connection(request.app.state.db_path)
    try:
        import_youtube_lesson(
            conn,
            request.app.state.media_dir,
            url,
            download_fn=request.app.state.youtube_download_fn,
            transcribe_fn=request.app.state.youtube_transcribe_fn,
            lesson_id=lesson_id,
        )
    finally:
        conn.close()


@router.post("/text")
async def post_text_lesson(request: Request, background_tasks: BackgroundTasks):
    content_type = request.headers.get("content-type", "")
    source_type = "text"
    source_url: str | None = None

    if content_type.startswith("multipart/form-data"):
        form = await request.form()
        title_val = form.get("title")
        title = title_val if isinstance(title_val, str) else str(title_val or "")
        title = title.strip()

        upload = form.get("file")
        text_val = form.get("text")
        text = text_val.strip() if isinstance(text_val, str) else None

        if upload is not None and hasattr(upload, "read"):
            data = await upload.read()
            filename = getattr(upload, "filename", "") or "book.epub"
            suffix = Path(filename).suffix or ".epub"
            tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
            tmp.write(data)
            tmp.close()
            try:
                with tempfile.TemporaryDirectory(prefix="epub-validate-") as validate_dir:
                    extract_epub_book(tmp.name, validate_dir)
            except Exception as exc:
                Path(tmp.name).unlink(missing_ok=True)
                raise HTTPException(
                    status_code=400, detail="could not read epub"
                ) from exc
            # Placeholder title until import reads dc:title (unless user overrode).
            placeholder = title or Path(filename).stem or "E-book"
            cursor = request.app.state.db.execute(
                "INSERT INTO lessons(title, source_type, source_url, status, progress) "
                "VALUES(?,?,?,?,?)",
                (placeholder, "epub", None, "pending", 0),
            )
            request.app.state.db.commit()
            lesson_id = cursor.lastrowid
            override = title or None
            if request.app.state.sync_jobs:
                _run_epub_import(request, lesson_id, tmp.name, override)
            else:
                background_tasks.add_task(
                    _run_epub_import, request, lesson_id, tmp.name, override
                )
            return {"id": lesson_id}
        if not title:
            raise HTTPException(status_code=422, detail="title required")
        if not text:
            raise HTTPException(status_code=422, detail="text or file required")
    else:
        try:
            body = TextLessonIn.model_validate(await request.json())
        except (json.JSONDecodeError, ValidationError) as exc:
            raise HTTPException(
                status_code=400, detail="invalid request body"
            ) from exc
        title = body.title.strip() if body.title else ""
        text = body.text.strip() if body.text else None
        source_url = body.url.strip() if body.url else None
        if source_url:
            try:
                page_title, text = fetch_url_text(source_url)
            except Exception as exc:
                raise HTTPException(
                    status_code=400, detail="could not fetch url"
                ) from exc
            title = page_title if not title else title
        elif not text:
            raise HTTPException(status_code=422, detail="text or url required")
        elif not title:
            raise HTTPException(status_code=422, detail="title required")

    cursor = request.app.state.db.execute(
        "INSERT INTO lessons(title, source_type, source_url, status, progress) "
        "VALUES(?,?,?,?,?)",
        (title, source_type, source_url, "pending", 0),
    )
    request.app.state.db.commit()
    lesson_id = cursor.lastrowid
    if request.app.state.sync_jobs:
        _run_import(request, lesson_id, title, text)
    else:
        background_tasks.add_task(_run_import, request, lesson_id, title, text)
    return {"id": lesson_id}


@router.post("/youtube")
def post_youtube_lesson(
    body: YouTubeLessonIn, request: Request, background_tasks: BackgroundTasks
):
    cursor = request.app.state.db.execute(
        "INSERT INTO lessons(title, source_type, source_url, status, progress) "
        "VALUES(?,?,?,?,?)",
        (body.url, "youtube", body.url, "pending", 0),
    )
    request.app.state.db.commit()
    lesson_id = cursor.lastrowid
    if request.app.state.sync_jobs:
        _run_youtube_import(request, lesson_id, body.url)
    else:
        background_tasks.add_task(_run_youtube_import, request, lesson_id, body.url)
    return {"id": lesson_id}


@router.get("")
def list_lessons(request: Request):
    rows = request.app.state.db.execute(
        f"SELECT {_LESSON_COLS} FROM lessons ORDER BY created_at DESC, id DESC"
    ).fetchall()
    return [_lesson_dict(row) for row in rows]


@router.get("/{lesson_id}")
def get_lesson(lesson_id: int, request: Request):
    # Own connection: shared app.state.db is not safe across FastAPI's threadpool,
    # and long N+1 token loops made that race easy to hit on big EPUB lessons.
    conn = get_connection(request.app.state.db_path)
    try:
        lesson = conn.execute(
            f"SELECT {_LESSON_COLS} FROM lessons WHERE id=?",
            (lesson_id,),
        ).fetchone()
        if lesson is None:
            raise HTTPException(status_code=404, detail="lesson not found")

        segments = conn.execute(
            "SELECT id, idx, start_ms, end_ms, text, chapter_id FROM segments "
            "WHERE lesson_id=? ORDER BY idx",
            (lesson_id,),
        ).fetchall()
        token_rows = conn.execute(
            "SELECT t.segment_id, t.idx, t.surface, t.key, "
            "COALESCE(w.status, 'unknown') AS status, w.gloss, w.note "
            "FROM tokens t "
            "JOIN segments s ON s.id=t.segment_id "
            "LEFT JOIN words w ON w.key=t.key "
            "WHERE s.lesson_id=? "
            "ORDER BY t.segment_id, t.idx",
            (lesson_id,),
        ).fetchall()
        tokens_by_segment: dict[int, list[dict]] = {}
        for row in token_rows:
            tokens_by_segment.setdefault(row["segment_id"], []).append(
                {
                    "idx": row["idx"],
                    "surface": row["surface"],
                    "key": row["key"],
                    "status": row["status"],
                    "gloss": row["gloss"],
                    "note": row["note"],
                }
            )

        result = _lesson_dict(lesson)
        result["segments"] = [
            {**dict(segment), "tokens": tokens_by_segment.get(segment["id"], [])}
            for segment in segments
        ]
        chapters = conn.execute(
            "SELECT id, idx, title, html FROM chapters WHERE lesson_id=? ORDER BY idx",
            (lesson_id,),
        ).fetchall()
        result["chapters"] = [dict(ch) for ch in chapters]
        return result
    finally:
        conn.close()


@router.patch("/{lesson_id}")
def patch_lesson(lesson_id: int, body: LessonPatch, request: Request):
    db = request.app.state.db
    row = db.execute(
        f"SELECT {_LESSON_COLS} FROM lessons WHERE id=?", (lesson_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="lesson not found")
    db.execute(
        "UPDATE lessons SET completed=? WHERE id=?",
        (1 if body.completed else 0, lesson_id),
    )
    db.commit()
    updated = db.execute(
        f"SELECT {_LESSON_COLS} FROM lessons WHERE id=?", (lesson_id,)
    ).fetchone()
    return _lesson_dict(updated)


@router.get("/{lesson_id}/status")
def get_lesson_status(lesson_id: int, request: Request):
    row = request.app.state.db.execute(
        "SELECT status, progress, error FROM lessons WHERE id=?", (lesson_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="lesson not found")
    return dict(row)


@router.delete("/{lesson_id}")
def delete_lesson(lesson_id: int, request: Request):
    db = request.app.state.db
    lesson = db.execute(
        "SELECT id, media_path FROM lessons WHERE id=?", (lesson_id,)
    ).fetchone()
    if lesson is None:
        raise HTTPException(status_code=404, detail="lesson not found")

    db.execute(
        "DELETE FROM tokens WHERE segment_id IN "
        "(SELECT id FROM segments WHERE lesson_id=?)",
        (lesson_id,),
    )
    db.execute("DELETE FROM segments WHERE lesson_id=?", (lesson_id,))
    db.execute("DELETE FROM chapters WHERE lesson_id=?", (lesson_id,))
    db.execute("DELETE FROM lessons WHERE id=?", (lesson_id,))
    db.commit()

    media_path = lesson["media_path"]
    if media_path:
        Path(media_path).unlink(missing_ok=True)
    Path(request.app.state.media_dir, f"lesson-{lesson_id}.wav").unlink(missing_ok=True)
    lesson_media = Path(request.app.state.media_dir) / "lessons" / str(lesson_id)
    if lesson_media.exists():
        for f in lesson_media.glob("*"):
            f.unlink(missing_ok=True)
        lesson_media.rmdir()
    return {"ok": True}
