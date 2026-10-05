import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.adapters.ollama import gloss_word
from app.models import WordPatch, WordOut
from app.db import upsert_word, get_word


class WordLookup(BaseModel):
    surface: str
    context: str

router = APIRouter(prefix="/api/words", tags=["words"])


@router.patch("/{key}", response_model=WordOut)
def patch_word(key: str, body: WordPatch, request: Request):
    conn = request.app.state.db
    existing = get_word(conn, key) or {"status": "unknown", "gloss": None, "note": None}
    status = body.status or existing["status"]
    gloss = body.gloss if body.gloss is not None else existing["gloss"]
    note = body.note if body.note is not None else existing["note"]
    upsert_word(conn, key, status, gloss=gloss, note=note)
    row = get_word(conn, key)
    return WordOut(**row)


@router.post("/{key}/lookup", response_model=WordOut)
def lookup_word(key: str, body: WordLookup, request: Request):
    conn = request.app.state.db
    existing = get_word(conn, key)
    if existing and existing.get("gloss"):
        return WordOut(**existing)
    gloss_fn = getattr(request.app.state, "gloss_fn", gloss_word)
    try:
        gloss = gloss_fn(body.surface, body.context)
    except (httpx.HTTPError, OSError):
        raise HTTPException(status_code=503, detail="Ollama unavailable")
    upsert_word(conn, key, "learning", gloss=gloss)
    return WordOut(**get_word(conn, key))
