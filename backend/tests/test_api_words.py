def test_patch_word_status(client):
    r = client.patch("/api/words/zit", json={"status": "known", "gloss": "sits"})
    assert r.status_code == 200
    assert r.json()["status"] == "known"
    assert r.json()["gloss"] == "sits"
