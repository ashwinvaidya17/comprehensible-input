import re

_WORD = re.compile(r"[A-Za-zÀ-öø-ÿÆæØøÅåÄäÖöÜü]+(?:'[A-Za-zÀ-öø-ÿ]+)?", re.UNICODE)


def normalize_key(surface: str) -> str:
    return surface.strip(".,!?;:\"'()[]").lower()


def tokenize(text: str) -> list[tuple[str, str]]:
    return [(m.group(0), normalize_key(m.group(0))) for m in _WORD.finditer(text)]
