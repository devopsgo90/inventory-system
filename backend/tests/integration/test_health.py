"""Health endpoints through the real app (T-004, T-113)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.integration.test_migrations import expected_head


@pytest.fixture()
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


def test_liveness(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_ready_needs_database(client: TestClient, engine) -> None:
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["database"] == "ok"
    assert body["migrations"] == expected_head()


def test_error_envelope_on_404(client: TestClient) -> None:
    res = client.get("/api/v1/nope")
    assert res.status_code == 404
    err = res.json()["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["request_id"]


def test_openapi_available(client: TestClient) -> None:
    res = client.get("/api/v1/openapi.json")
    assert res.status_code == 200
    assert res.json()["info"]["title"] == "Inventory Management System API"
