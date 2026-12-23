from fastapi.testclient import TestClient

from app.api.v1.endpoints import health as health_module


def test_liveness(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert body["request_id"]


def test_readiness_ok(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(health_module, "check_database", lambda: True)
    monkeypatch.setattr(health_module, "check_redis", lambda: True)
    monkeypatch.setattr(health_module, "check_qdrant", lambda: True)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["checks"] == {"database": True, "redis": True, "qdrant": True}


def test_readiness_reports_dependency_failure(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(health_module, "check_database", lambda: False)
    monkeypatch.setattr(health_module, "check_redis", lambda: True)
    monkeypatch.setattr(health_module, "check_qdrant", lambda: True)

    response = client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "SERVICE_UNAVAILABLE"
    assert body["details"] == [{"field": "database", "reason": "unavailable"}]


def test_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "client-req-001"})
    assert response.headers["X-Request-ID"] == "client-req-001"
    assert response.json()["request_id"] == "client-req-001"
