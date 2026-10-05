import wave, struct
from pathlib import Path
from app.adapters.tts import synthesize


def make_fake_piper(bin_path: Path):
    # writes 0.1s silent mono 22050Hz wav to stdout path arg — keep simple:
    # piper CLI: piper --model M --output_file O < input
    bin_path.write_text(
        "#!/bin/sh\n"
        "out=''\n"
        "while [ $# -gt 0 ]; do\n"
        "  if [ \"$1\" = '--output_file' ]; then out=$2; shift; fi\n"
        "  shift\n"
        "done\n"
        "python3 - <<'PY' \"$out\"\n"
        "import sys, wave, struct\n"
        "p=sys.argv[1]\n"
        "with wave.open(p,'w') as w:\n"
        "  w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)\n"
        "  w.writeframes(struct.pack('<'+('h'*2205), *([0]*2205)))\n"
        "PY\n"
    )
    bin_path.chmod(0o755)


def test_synthesize_timings(tmp_path):
    piper = tmp_path / "piper"
    make_fake_piper(piper)
    model = tmp_path / "model.onnx"
    model.write_text("x")
    out = tmp_path / "out.wav"
    timings = synthesize(
        ["Een.", "Twee."], str(out), piper_bin=str(piper), model_path=str(model)
    )
    assert out.exists()
    assert len(timings) == 2
    assert timings[0][0] == 0
    assert timings[0][1] > 0
    assert timings[1][0] == timings[0][1]
