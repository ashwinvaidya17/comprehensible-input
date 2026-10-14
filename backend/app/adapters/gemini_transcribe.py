import json
import mimetypes
import re
import time
from pathlib import Path

import httpx

from app.adapters.gemini import BASE_URL

UPLOAD_URL = "https://generativelanguage.googleapis.com/upload/v1beta/files"
_OFFSET_RE = re.compile(r"^([\d.]+)s?$")
_LANG = {"nl": "nl-NL", "en": "en-US", "de": "de-DE", "fr": "fr-FR"}

# Dedicated STT model often returns 503 under load; Flash audio is the backup.
DEFAULT_MODEL = "gemini-3.5-transcribe"
DEFAULT_FALLBACK_MODEL = "gemini-3.8-flash"

FLASH_PROMPT = """Transcribe this Dutch audio for language learners.
Return ONLY a JSON array (no markdown fences) of line-sized segments:
[{"start_ms":0,"end_ms":2500,"text":"Eerste zin."}, ...]
Times are milliseconds from the start of the audio. One sentence (or short clause) per object."""


def parse_offset_ms(value: str | float | int | None) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return int(float(value) * 1000)
    m = _OFFSET_RE.match(str(value).strip())
    if not m:
        raise ValueError(f"bad offset {value!r}")
    return int(float(m.group(1)) * 1000)


def words_to_segments(
    words: list[dict],
    *,
    max_gap_ms: int = 750,
    max_chars: int = 140,
) -> list[dict]:
    """Fold word timestamps into line-sized segments (Whisper-shaped)."""
    segments: list[dict] = []
    cur: list[str] = []
    start_ms: int | None = None
    end_ms = 0
    for w in words:
        word = (w.get("word") or "").strip()
        if not word:
            continue
        w_start = parse_offset_ms(w.get("startOffset") or w.get("start_offset"))
        w_end = parse_offset_ms(w.get("endOffset") or w.get("end_offset")) or w_start
        overflow = cur and (
            w_start - end_ms > max_gap_ms
            or len(" ".join(cur)) + 1 + len(word) > max_chars
        )
        if overflow:
            segments.append(
                {"start_ms": start_ms or 0, "end_ms": end_ms, "text": " ".join(cur)}
            )
            cur = []
            start_ms = None
        if not cur:
            start_ms = w_start
        cur.append(word)
        end_ms = w_end
    if cur:
        segments.append(
            {"start_ms": start_ms or 0, "end_ms": end_ms, "text": " ".join(cur)}
        )
    return segments


def _mime_for(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    if guessed and guessed.startswith("audio/"):
        return guessed
    ext = path.suffix.lower()
    return {
        ".webm": "audio/webm",
        ".m4a": "audio/mp4",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
        ".flac": "audio/flac",
    }.get(ext, "audio/mpeg")


def upload_file(
    path: str | Path,
    *,
    api_key: str,
    client: httpx.Client,
) -> tuple[str, str]:
    path = Path(path)
    data = path.read_bytes()
    mime = _mime_for(path)
    start = client.post(
        UPLOAD_URL,
        headers={
            "x-goog-api-key": api_key,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(data)),
            "X-Goog-Upload-Header-Content-Type": mime,
            "Content-Type": "application/json",
        },
        json={"file": {"display_name": path.name}},
    )
    start.raise_for_status()
    upload_url = start.headers.get("x-goog-upload-url") or start.headers.get(
        "X-Goog-Upload-URL"
    )
    if not upload_url:
        raise RuntimeError("Gemini Files upload missing X-Goog-Upload-URL")
    done = client.post(
        upload_url,
        headers={
            "Content-Length": str(len(data)),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        },
        content=data,
    )
    done.raise_for_status()
    info = done.json()["file"]
    name = info.get("name")
    uri = info.get("uri")
    for _ in range(120):
        state = (info.get("state") or "").upper()
        if state in ("", "ACTIVE"):
            break
        if state == "FAILED":
            raise RuntimeError(f"Gemini file processing failed: {info}")
        time.sleep(1)
        if not name:
            break
        poll = client.get(
            f"{BASE_URL}/{name}",
            headers={"x-goog-api-key": api_key},
        )
        poll.raise_for_status()
        info = poll.json()
        uri = info.get("uri") or uri
    if not uri:
        raise RuntimeError("Gemini file upload returned no uri")
    return uri, mime


def _extract_words(payload: dict) -> list[dict]:
    words: list[dict] = []
    for cand in payload.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            tr = part.get("audioTranscription") or part.get("audio_transcription")
            if not tr:
                continue
            words.extend(tr.get("words") or [])
    return words


def _candidate_text(payload: dict) -> str:
    text = ""
    for cand in payload.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            text += part.get("text") or ""
    return text.strip()


def _parse_flash_segments(text: str) -> list[dict]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    data = json.loads(cleaned)
    if not isinstance(data, list) or not data:
        raise ValueError("expected non-empty JSON array")
    out: list[dict] = []
    for row in data:
        text_row = str(row.get("text") or "").strip()
        if not text_row:
            continue
        out.append(
            {
                "start_ms": int(row.get("start_ms") or 0),
                "end_ms": int(row.get("end_ms") or 0),
                "text": text_row,
            }
        )
    if not out:
        raise ValueError("no segments in JSON")
    return out


def _post_generate(
    client: httpx.Client,
    *,
    api_key: str,
    model: str,
    body: dict,
    retries: int = 3,
) -> dict:
    last: httpx.HTTPStatusError | None = None
    for attempt in range(retries):
        r = client.post(
            f"{BASE_URL}/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key},
            json=body,
        )
        if r.status_code in (429, 503):
            last = httpx.HTTPStatusError(
                f"{r.status_code} from {model}: {r.text[:300]}",
                request=r.request,
                response=r,
            )
            time.sleep(1.5 * (2**attempt))
            continue
        r.raise_for_status()
        return r.json()
    assert last is not None
    raise last


def _segments_from_transcribe_response(payload: dict) -> list[dict]:
    words = _extract_words(payload)
    if words:
        return words_to_segments(words)
    text = _candidate_text(payload)
    if not text:
        raise RuntimeError("Gemini transcription returned no words or text")
    return [{"start_ms": 0, "end_ms": 2000, "text": text}]


def _transcribe_dedicated(
    *,
    client: httpx.Client,
    api_key: str,
    model: str,
    file_uri: str,
    mime: str,
    lang: str,
) -> list[dict]:
    body = {
        "contents": [
            {"parts": [{"fileData": {"fileUri": file_uri, "mimeType": mime}}]}
        ],
        "generationConfig": {
            "audioTranscriptionConfig": {
                "wordTimestamp": True,
                "languageCodes": [lang] if lang else [],
            }
        },
    }
    payload = _post_generate(client, api_key=api_key, model=model, body=body)
    return _segments_from_transcribe_response(payload)


def _transcribe_flash(
    *,
    client: httpx.Client,
    api_key: str,
    model: str,
    file_uri: str,
    mime: str,
) -> list[dict]:
    body = {
        "contents": [
            {
                "parts": [
                    {"text": FLASH_PROMPT},
                    {"fileData": {"fileUri": file_uri, "mimeType": mime}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 8192},
    }
    payload = _post_generate(client, api_key=api_key, model=model, body=body)
    return _parse_flash_segments(_candidate_text(payload))


def transcribe(
    audio_path: str,
    language: str = "nl",
    *,
    api_key: str,
    client: httpx.Client | None = None,
    model: str = DEFAULT_MODEL,
    fallback_model: str = DEFAULT_FALLBACK_MODEL,
) -> list[dict]:
    own = client is None
    client = client or httpx.Client(timeout=300.0)
    try:
        file_uri, mime = upload_file(audio_path, api_key=api_key, client=client)
        lang = _LANG.get(language, language)
        try:
            return _transcribe_dedicated(
                client=client,
                api_key=api_key,
                model=model,
                file_uri=file_uri,
                mime=mime,
                lang=lang,
            )
        except httpx.HTTPStatusError as exc:
            # 503/429 after retries → try Flash audio understanding.
            if exc.response is None or exc.response.status_code not in (429, 503):
                raise
            if not fallback_model or fallback_model == model:
                raise
            return _transcribe_flash(
                client=client,
                api_key=api_key,
                model=fallback_model,
                file_uri=file_uri,
                mime=mime,
            )
    finally:
        if own:
            client.close()
