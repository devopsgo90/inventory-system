from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import InsufficientStock, NotFound, register_exception_handlers


@pytest.fixture()
def client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():  # pragma: no cover
        raise InsufficientStock(
            "Stock is not sufficient for 1 item.",
            details=[{"item_id": 12, "requested": "10.000", "available": "4.000"}],
        )

    @app.get("/crash")
    def crash():  # pragma: no cover
        msg = "kaboom"
        raise RuntimeError(msg)

    @app.get("/bad-input")
    def bad_input(q: int):  # pragma: no cover
        return {"q": q}

    return TestClient(app, raise_server_exceptions=False)


def test_app_error_envelope(client: TestClient) -> None:
    res = client.get("/boom")
    assert res.status_code == 409
    body = res.json()["error"]
    assert body["code"] == "INSUFFICIENT_STOCK"
    assert body["details"][0]["item_id"] == 12
    assert "request_id" in body


def test_validation_error_uses_same_shape(client: TestClient) -> None:
    res = client.get("/bad-input", params={"q": "abc"})
    assert res.status_code == 422
    body = res.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["field"] == "q"


def test_unhandled_error_returns_safe_envelope(client: TestClient) -> None:
    res = client.get("/crash")
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "INTERNAL"
    assert "kaboom" not in res.text


def test_request_id_in_envelope(client: TestClient) -> None:
    # Without the middleware the correlation id falls back to "-".
    res = client.get("/boom")
    assert res.json()["error"]["request_id"] == "-"


def test_not_found_subclass() -> None:
    assert NotFound("x").http_status == 404
