from unittest.mock import patch


def test_liveness_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_readiness_reports_unreachable_database(client):
    with patch("app.health.check_database", return_value=False):
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"


def test_openapi_is_published(client):
    assert client.get("/openapi.json").status_code == 200
