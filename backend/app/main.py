import os
import wave
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.adapters.ollama import gloss_word
from app.adapters.tts import synthesize
from app.adapters.whisper import transcribe
from app.adapters.ytdlp import download_audio
from app.db import get_connection, init_schema
from app.routers import lessons, words


def stub_tts(texts: list[str], out_path: str) -> list[tuple[int, int]]:
    sample_rate = 22050
    with wave.open(out_path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\0\0" * sample_rate * 2 * len(texts))
    return [(i * 2000, (i + 1) * 2000) for i in range(len(texts))]


def _make_tts_fn():
    model = os.environ.get("PIPER_MODEL")
    if not model:
        return stub_tts
    piper_bin = os.environ.get("PIPER_BIN", "piper")

    def tts_fn(texts: list[str], out_path: str) -> list[tuple[int, int]]:
        return synthesize(texts, out_path, piper_bin=piper_bin, model_path=model)

    return tts_fn


def _make_gloss_fn():
    model = os.environ.get("OLLAMA_MODEL", "llama3.2")
    base_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

    def gloss_fn(surface: str, context: str) -> str:
        return gloss_word(surface, context, model=model, base_url=base_url)

    return gloss_fn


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
    app.state.youtube_download_fn = download_audio
    app.state.youtube_transcribe_fn = transcribe
    app.state.gloss_fn = _make_gloss_fn()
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
