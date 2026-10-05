import pytest
from fastapi.testclient import TestClient

from app.db import init_schema, get_connection
from app.main import create_app, stub_tts


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = str(tmp_path / "app.db")
    media = tmp_path / "media"
    media.mkdir()
    app = create_app(db_path=db, media_dir=str(media))
    app.state.sync_jobs = True
    app.state.tts_fn = stub_tts
    init_schema(get_connection(db))
    return TestClient(app)
