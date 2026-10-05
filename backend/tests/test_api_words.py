import httpx


def test_lookup_word_ollama_unavailable(client):
    def fail_gloss(surface: str, context: str) -> str:
        raise httpx.ConnectError("connection refused")

    client.app.state.gloss_fn = fail_gloss
    r = client.post(
        "/api/words/zit/lookup",
        json={"surface": "zit", "context": "De kat zit op de mat."},
    )
    assert r.status_code == 503
    assert r.json()["detail"] == "Ollama unavailable"


def test_patch_word_status(client):
    r = client.patch("/api/words/zit", json={"status": "known", "gloss": "sits"})
    assert r.status_code == 200
    assert r.json()["status"] == "known"
    assert r.json()["gloss"] == "sits"
