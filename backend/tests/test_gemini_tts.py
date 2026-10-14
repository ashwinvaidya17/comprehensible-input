import base64
import io
import struct
import wave

import httpx

from app.adapters.gemini_tts import synthesize


def _tiny_wav_bytes(frames: int = 2205, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<" + ("h" * frames), *([0] * frames)))
    return buf.getvalue()


def test_synthesize_gemini_timings(tmp_path):
    wav_b64 = base64.b64encode(_tiny_wav_bytes()).decode("ascii")
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert request.headers.get("x-goog-api-key") == "test-key"
        assert "gemini-3.8-flash-lite-tts" in str(request.url)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "audio/wav",
                                        "data": wav_b64,
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    out = tmp_path / "out.wav"
    with httpx.Client(
        transport=transport,
        base_url="https://generativelanguage.googleapis.com/v1beta",
    ) as client:
        timings = synthesize(
            ["Een.", "Twee."],
            str(out),
            api_key="test-key",
            client=client,
        )
    assert out.exists()
    assert calls["n"] == 2
    assert len(timings) == 2
    assert timings[0][0] == 0
    assert timings[0][1] > 0
    assert timings[1][0] == timings[0][1]
