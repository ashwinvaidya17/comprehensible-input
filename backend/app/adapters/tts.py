import subprocess
import tempfile
import wave
from pathlib import Path


def _wav_duration_ms(path: str) -> int:
    with wave.open(path, "rb") as w:
        frames = w.getnframes()
        rate = w.getframerate()
        return int(frames / rate * 1000)


def _run_piper(text: str, out_wav: str, piper_bin: str, model_path: str) -> None:
    if not text.strip() or not any(c.isalpha() for c in text):
        raise ValueError(f"piper needs speakable text, got {text!r}")
    subprocess.run(
        [piper_bin, "--model", model_path, "--output_file", out_wav],
        input=text.encode("utf-8"),
        check=True,
    )


def _concat_wavs(paths: list[str], out_path: str) -> None:
    with wave.open(paths[0], "rb") as first:
        params = first.getparams()
        frames = [first.readframes(first.getnframes())]
    for p in paths[1:]:
        with wave.open(p, "rb") as w:
            frames.append(w.readframes(w.getnframes()))
    with wave.open(out_path, "wb") as out:
        out.setparams(params)
        for f in frames:
            out.writeframes(f)


def synthesize(
    texts: list[str],
    out_path: str,
    *,
    piper_bin: str,
    model_path: str,
) -> list[tuple[int, int]]:
    if not texts:
        raise ValueError("texts must not be empty")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        part_paths: list[str] = []
        timings: list[tuple[int, int]] = []
        cursor = 0
        for i, text in enumerate(texts):
            part = str(tmp_dir / f"part-{i}.wav")
            _run_piper(text, part, piper_bin, model_path)
            dur = _wav_duration_ms(part)
            timings.append((cursor, cursor + dur))
            cursor += dur
            part_paths.append(part)
        _concat_wavs(part_paths, out_path)
    return timings
