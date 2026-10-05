from pydantic import BaseModel
from typing import Literal

WordStatus = Literal["unknown", "learning", "known"]


class WordPatch(BaseModel):
    status: WordStatus | None = None
    gloss: str | None = None
    note: str | None = None


class WordOut(BaseModel):
    key: str
    status: WordStatus
    gloss: str | None
    note: str | None
