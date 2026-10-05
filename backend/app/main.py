import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.adapters.tts import synthesize
from app.db import get_connection, init_schema
from app.routers import lessons, words


def stub_tts(texts: list[str], out_path: str) -> list[tuple[int, int]]:
    Path(out_path).write_bytes(b"RIFF")
    return [(i * 2000, (i + 1) * 2000) for i in range(len(texts))]


def _make_tts_fn():
    model = os.environ.get("PIPER_MODEL")
    if not model:
        return stub_tts
    piper_bin = os.environ.get("PIPER_BIN", "piper")

    def tts_fn(texts: list[str], out_path: str) -> list[tuple[int, int]]:
        return synthesize(texts, out_path, piper_bin=piper_bin, model_path=model)

    return tts_fn


def create_app(db_path: str = "data/app.db", media_dir: str = "media") -> FastAPI:
    app = FastAPI(title="Comprehensible Input")
    Path(media_dir).mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    init_schema(conn)
    app.state.db = conn
    app.state.media_dir = media_dir
    app.state.db_path = db_path
    app.state.sync_jobs = False
    app.state.tts_fn = _make_tts_fn()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(lessons.router)
    app.include_router(words.router)
    app.mount("/media", StaticFiles(directory=media_dir), name="media")
    return app


app = create_app()
