import os
import wave
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from importlib import import_module

from app.adapters import gemini as gemini_adapter
from app.adapters import gemini_transcribe
from app.adapters import gemini_tts
from app.adapters import ollama as ollama_adapter
from app.adapters import tts as piper_tts
from app.adapters import whisper as whisper_adapter
from app.adapters.ytdlp import download_audio
from app.db import get_connection, init_schema
from app.routers import lessons, words

_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # backend/.env overrides



def stub_tts(texts: list[str], out_path: str) -> list[tuple[int, int]]:
    sample_rate = 22050
    with wave.open(out_path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\0\0" * sample_rate * 2 * len(texts))
    return [(i * 2000, (i + 1) * 2000) for i in range(len(texts))]


def _gemini_api_key() -> str | None:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def _make_tts_fn():
    # TTS_PROVIDER=gemini|piper; if unset, Gemini when API key is set, else Piper.
    provider = os.environ.get("TTS_PROVIDER", "").strip().lower()
    gemini_key = _gemini_api_key()
    use_gemini = provider == "gemini" or (not provider and bool(gemini_key))
    if use_gemini:
        if not gemini_key:
            raise RuntimeError("TTS_PROVIDER=gemini requires GEMINI_API_KEY")
        model = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
        voice = os.environ.get("GEMINI_TTS_VOICE", "Kore")

        def tts_fn(texts: list[str], out_path: str) -> list[tuple[int, int]]:
            return gemini_tts.synthesize(
                texts, out_path, api_key=gemini_key, model=model, voice=voice
            )

        return tts_fn

    model = os.environ.get("PIPER_MODEL")
    if not model:
        return stub_tts
    model_path = Path(model)
    if not model_path.is_absolute():
        model_path = _REPO_ROOT / model_path
    piper_bin = os.environ.get("PIPER_BIN", "piper")

    def tts_fn(texts: list[str], out_path: str) -> list[tuple[int, int]]:
        return piper_tts.synthesize(
            texts, out_path, piper_bin=piper_bin, model_path=str(model_path)
        )

    return tts_fn


def _make_gloss_fn():
    # GLOSS_PROVIDER=gemini|ollama; if unset, Gemini when GEMINI_API_KEY is set.
    provider = os.environ.get("GLOSS_PROVIDER", "").strip().lower()
    gemini_key = _gemini_api_key()
    use_gemini = provider == "gemini" or (not provider and bool(gemini_key))
    if use_gemini:
        if not gemini_key:
            raise RuntimeError("GLOSS_PROVIDER=gemini requires GEMINI_API_KEY")
        model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")

        def gloss_fn(surface: str, context: str) -> str:
            return gemini_adapter.gloss_word(
                surface, context, api_key=gemini_key, model=model
            )

        return gloss_fn

    model = os.environ.get("OLLAMA_MODEL", "llama3.2")
    base_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

    def gloss_fn(surface: str, context: str) -> str:
        return ollama_adapter.gloss_word(
            surface, context, model=model, base_url=base_url
        )

    return gloss_fn


def _whisper_available() -> bool:
    try:
        import_module("faster_whisper")
        return True
    except ImportError:
        return False


def _make_transcribe_fn():
    # TRANSCRIBE_PROVIDER=gemini|whisper; default: Whisper if installed, else Gemini.
    provider = os.environ.get("TRANSCRIBE_PROVIDER", "").strip().lower()
    gemini_key = _gemini_api_key()
    model = os.environ.get("GEMINI_TRANSCRIBE_MODEL", "gemini-3.5-transcribe")
    fallback = os.environ.get(
        "GEMINI_TRANSCRIBE_FALLBACK_MODEL",
        os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    )

    def gemini_fn(audio_path: str, language: str = "nl") -> list[dict]:
        if not gemini_key:
            raise RuntimeError("Gemini transcription requires GEMINI_API_KEY")
        return gemini_transcribe.transcribe(
            audio_path,
            language,
            api_key=gemini_key,
            model=model,
            fallback_model=fallback,
        )

    if provider == "gemini":
        return gemini_fn
    if provider == "whisper":
        return whisper_adapter.transcribe
    if _whisper_available():
        return whisper_adapter.transcribe
    if gemini_key:
        return gemini_fn

    def missing(audio_path: str, language: str = "nl") -> list[dict]:
        raise RuntimeError(
            "No transcription backend: install faster-whisper (--extra ml) "
            "or set GEMINI_API_KEY"
        )

    return missing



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
    app.state.youtube_transcribe_fn = _make_transcribe_fn()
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
    # Production: serve Vite build (hash routes; html=True covers unknown paths).
    frontend_dist = _REPO_ROOT / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount(
            "/",
            StaticFiles(directory=str(frontend_dist), html=True),
            name="frontend",
        )
    return app


app = create_app()
