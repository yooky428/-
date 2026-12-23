from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from app.core.exceptions import register_exception_handlers


def test_unknown_route_uses_unified_error(client: TestClient) -> None:
    response = client.get("/api/v1/not-exists")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "NOT_FOUND"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_validation_error_shape() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/items")
    def items(page: int = Query(ge=1)) -> dict:  # pragma: no cover - 仅用于触发校验
        return {"page": page}

    response = TestClient(app).get("/items", params={"page": 0})
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["field"] == "page"
