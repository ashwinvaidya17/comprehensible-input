import httpx

from app.adapters.gemini_transcribe import (
    parse_offset_ms,
    words_to_segments,
    transcribe,
)


def test_parse_offset_ms():
    assert parse_offset_ms("0.100s") == 100
    assert parse_offset_ms("1.5s") == 1500
    assert parse_offset_ms(2.0) == 2000


def test_words_to_segments_splits_on_gap():
    words = [
        {"word": "De", "startOffset": "0s", "endOffset": "0.2s"},
        {"word": "kat", "startOffset": "0.25s", "endOffset": "0.5s"},
        {"word": "zit.", "startOffset": "2.0s", "endOffset": "2.3s"},
    ]
    segs = words_to_segments(words, max_gap_ms=750)
    assert len(segs) == 2
    assert segs[0]["text"] == "De kat"
    assert segs[0]["start_ms"] == 0
    assert segs[1]["text"] == "zit."
    assert segs[1]["start_ms"] == 2000


def test_transcribe_upload_and_words(tmp_path):
    audio = tmp_path / "clip.mp3"
    audio.write_bytes(b"fake-audio-bytes")
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path.endswith("/upload/v1beta/files"):
            return httpx.Response(
                200,
                headers={
                    "x-goog-upload-url": "https://generativelanguage.googleapis.com/upload/session/1"
                },
            )
        if "/upload/session/" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "file": {
                        "name": "files/abc",
                        "uri": "https://generativelanguage.googleapis.com/v1beta/files/abc",
                        "state": "ACTIVE",
                    }
                },
            )
        if "generateContent" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "audioTranscription": {
                                            "words": [
                                                {
                                                    "word": "Hallo",
                                                    "startOffset": "0s",
                                                    "endOffset": "0.4s",
                                                },
                                                {
                                                    "word": "wereld",
                                                    "startOffset": "0.5s",
                                                    "endOffset": "0.9s",
                                                },
                                            ]
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        return httpx.Response(404, text=str(request.url))

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        segs = transcribe(
            str(audio),
            "nl",
            api_key="test-key",
            client=client,
        )
    assert len(segs) == 1
    assert segs[0]["text"] == "Hallo wereld"
    assert segs[0]["start_ms"] == 0
    assert segs[0]["end_ms"] == 900
    assert any("generateContent" in c for c in calls)


def test_transcribe_falls_back_to_flash_on_503(tmp_path, monkeypatch):
    audio = tmp_path / "clip.mp3"
    audio.write_bytes(b"fake-audio-bytes")
    monkeypatch.setattr("app.adapters.gemini_transcribe.time.sleep", lambda *_: None)
    models_hit: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/upload/v1beta/files"):
            return httpx.Response(
                200,
                headers={
                    "x-goog-upload-url": "https://generativelanguage.googleapis.com/upload/session/1"
                },
            )
        if "/upload/session/" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "file": {
                        "name": "files/abc",
                        "uri": "https://generativelanguage.googleapis.com/v1beta/files/abc",
                        "state": "ACTIVE",
                    }
                },
            )
        if "generateContent" in str(request.url):
            model = str(request.url).split("/models/")[1].split(":")[0]
            models_hit.append(model)
            if model == "gemini-3.5-transcribe":
                return httpx.Response(
                    503, json={"error": {"message": "high demand", "status": "UNAVAILABLE"}}
                )
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": '[{"start_ms":0,"end_ms":1500,"text":"Hallo wereld."}]'
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        return httpx.Response(404, text=str(request.url))

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        segs = transcribe(
            str(audio),
            "nl",
            api_key="test-key",
            client=client,
            model="gemini-3.5-transcribe",
            fallback_model="gemini-3.8-flash",
        )
    assert segs == [{"start_ms": 0, "end_ms": 1500, "text": "Hallo wereld."}]
    assert "gemini-3.5-transcribe" in models_hit
    assert "gemini-3.8-flash" in models_hit

