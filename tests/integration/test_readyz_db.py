def test_readyz_ok_with_live_database(db_client):
    response = db_client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
