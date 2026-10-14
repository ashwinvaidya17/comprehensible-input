import re

_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    # Drop punctuation-only crumbs (e.g. lone ";" from scraped pages) — Piper dies on them.
    return [
        part.strip()
        for part in _SPLIT.split(text)
        if part.strip() and any(c.isalpha() for c in part)
    ]
