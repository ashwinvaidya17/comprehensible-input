import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import init_schema, get_connection


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = str(tmp_path / "app.db")
    media = tmp_path / "media"
    media.mkdir()
    app = create_app(db_path=db, media_dir=str(media))
    init_schema(get_connection(db))
    return TestClient(app)
