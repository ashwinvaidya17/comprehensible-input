from fastapi import APIRouter, Request
from app.models import WordPatch, WordOut
from app.db import upsert_word, get_word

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
def lookup_word(key: str, request: Request, surface: str = "", context: str = ""):
    """Stub until Task 6: if no gloss, set a placeholder and status learning."""
    conn = request.app.state.db
    existing = get_word(conn, key)
    if existing and existing.get("gloss"):
        return WordOut(**existing)
    gloss = f"(lookup pending) {surface or key}"
    upsert_word(conn, key, "learning", gloss=gloss)
    return WordOut(**get_word(conn, key))
