from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app, stub_tts


def test_serves_frontend_dist_when_present(tmp_path, monkeypatch):
    dist = tmp_path / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>ci</title>", encoding="utf-8")
    (dist / "assets").mkdir()
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")

    monkeypatch.setattr("app.main._REPO_ROOT", tmp_path)

    app = create_app(db_path=str(tmp_path / "app.db"), media_dir=str(tmp_path / "media"))
    app.state.tts_fn = stub_tts
    app.state.sync_jobs = True
    client = TestClient(app)

    r = client.get("/")
    assert r.status_code == 200
    assert "ci" in r.text

    r = client.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log" in r.text

    # API still works with SPA mounted
    assert client.get("/api/lessons").status_code == 200


def test_skips_spa_when_dist_missing(tmp_path, monkeypatch):
    monkeypatch.setattr("app.main._REPO_ROOT", tmp_path)
    assert not (tmp_path / "frontend" / "dist").is_dir()
    app = create_app(db_path=str(tmp_path / "app.db"), media_dir=str(tmp_path / "media"))
    client = TestClient(app)
    assert client.get("/api/lessons").status_code == 200
