from app.db import get_connection, init_schema, upsert_word, get_word
from app.tokenize import tokenize, normalize_key


def test_normalize_and_tokenize_dutch():
    assert normalize_key("Zit!") == "zit"
    tokens = tokenize("De kat zit op de mat.")
    surfaces = [s for s, _ in tokens]
    keys = [k for _, k in tokens]
    assert surfaces == ["De", "kat", "zit", "op", "de", "mat"]
    assert keys == ["de", "kat", "zit", "op", "de", "mat"]


def test_word_status_roundtrip(tmp_path):
    conn = get_connection(str(tmp_path / "t.db"))
    init_schema(conn)
    upsert_word(conn, "zit", "known", gloss="sits")
    row = get_word(conn, "zit")
    assert row == {"key": "zit", "status": "known", "gloss": "sits", "note": None}
