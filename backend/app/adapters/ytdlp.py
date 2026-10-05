from importlib import import_module
from pathlib import Path


def download_audio(url: str, out_dir: str) -> Path:
    yt_dlp = import_module("yt_dlp")
    options = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "outtmpl": str(Path(out_dir) / "%(id)s.%(ext)s"),
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        info = downloader.extract_info(url, download=True)
        return Path(info["requested_downloads"][0]["filepath"])
