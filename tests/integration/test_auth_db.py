from fastapi.testclient import TestClient
from sqlalchemy import text


def test_unauthenticated_post_returns_401_and_adds_no_row(clean_db):
    from notes_service.main import create_app

    with TestClient(create_app()) as anon:
        response = anon.post("/notes", json={"title": "should not be saved"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Basic"
    with clean_db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM notes")).scalar_one() == 0
