def test_readyz_ok_with_live_database(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_healthz_ok(client):
    assert client.get("/healthz").status_code == 200
