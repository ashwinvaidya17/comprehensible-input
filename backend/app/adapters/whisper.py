from importlib import import_module


def transcribe(audio_path: str, language: str = "nl") -> list[dict]:
    faster_whisper = import_module("faster_whisper")
    model = faster_whisper.WhisperModel("small", compute_type="int8")
    segments, _ = model.transcribe(audio_path, language=language)
    return [
        {
            "start_ms": round(segment.start * 1000),
            "end_ms": round(segment.end * 1000),
            "text": segment.text.strip(),
        }
        for segment in segments
    ]
