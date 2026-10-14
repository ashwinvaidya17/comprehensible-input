import base64
import tempfile
from pathlib import Path

import httpx

from app.adapters.gemini import BASE_URL
from app.adapters.tts import _concat_wavs, _wav_duration_ms

DUTCH_STYLE = "Clear, natural Dutch narration for language learners. Steady pace."


def _speak_one(
    text: str,
    out_wav: str,
    *,
    api_key: str,
    model: str,
    voice: str,
    client: httpx.Client,
) -> None:
    if not text.strip() or not any(c.isalpha() for c in text):
        raise ValueError(f"tts needs speakable text, got {text!r}")
    r = client.post(
        f"/models/{model}:generateContent",
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": text,
                            "speech_metadata": {"style": DUTCH_STYLE},
                        }
                    ],
                }
            ],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": voice}},
            },
        },
    )
    r.raise_for_status()
    part = r.json()["candidates"][0]["content"]["parts"][0]
    raw = part.get("inlineData") or part.get("inline_data") or {}
    data_b64 = raw.get("data")
    if not data_b64:
        raise RuntimeError("Gemini TTS response missing audio data")
    Path(out_wav).write_bytes(base64.b64decode(data_b64))


def synthesize(
    texts: list[str],
    out_path: str,
    *,
    api_key: str,
    model: str = "gemini-3.8-flash-lite-tts",
    voice: str = "Kore",
    client: httpx.Client | None = None,
) -> list[tuple[int, int]]:
    if not texts:
        raise ValueError("texts must not be empty")
    own = client is None
    client = client or httpx.Client(base_url=BASE_URL, timeout=120.0)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            part_paths: list[str] = []
            timings: list[tuple[int, int]] = []
            cursor = 0
            for i, text in enumerate(texts):
                part = str(tmp_dir / f"part-{i}.wav")
                _speak_one(
                    text, part, api_key=api_key, model=model, voice=voice, client=client
                )
                dur = _wav_duration_ms(part)
                timings.append((cursor, cursor + dur))
                cursor += dur
                part_paths.append(part)
            _concat_wavs(part_paths, out_path)
        return timings
    finally:
        if own:
            client.close()
