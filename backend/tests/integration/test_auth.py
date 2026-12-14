"""Auth endpoints end-to-end (T-203..T-206, T-212 partial)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import STRONG_PW, auth_header, fresh_user, login

pytestmark = pytest.mark.integration


@pytest.fixture()
def staff(db, roles):
    return fresh_user(db, roles["Staff"])


# --- login ---


def test_login_success_returns_access_and_cookie(client, db, staff) -> None:
    res = login(client, staff.username)
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 15 * 60
    assert body["user"]["username"] == staff.username
    assert "dashboard:view" in body["user"]["permissions"]
    assert client.cookies.get("refresh_token")


def test_login_error_does_not_disclose_user_existence(client, db, staff) -> None:
    wrong = login(client, staff.username, "wrong-password-here")
    unknown = login(client, "nobody-here-xyz", "wrong-password-here")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert wrong.json()["error"]["code"] == "UNAUTHENTICATED"


def test_lockout_after_five_failures(client, db, staff) -> None:
    for _ in range(5):
        assert login(client, staff.username, "wrong-password-here").status_code == 401
    assert login(client, staff.username).status_code == 401  # correct but locked


def test_inactive_user_cannot_login(client, db, roles) -> None:
    user = fresh_user(db, roles["Staff"], active=False)
    assert login(client, user.username).status_code == 401


def test_login_writes_audit_rows(client, db, staff, engine) -> None:
    login(client, staff.username)
    login(client, staff.username, "wrong-password-here")
    from sqlalchemy import text

    with engine.connect() as conn:
        ok = conn.execute(
            text("SELECT count(*) FROM audit_logs WHERE action='login_success'")
        ).scalar()
        bad = conn.execute(
            text("SELECT count(*) FROM audit_logs WHERE action='login_failure'")
        ).scalar()
    assert ok >= 1 and bad >= 1  # failure rows survive via detached session


# --- refresh ---


def _raw_cookie(client: TestClient) -> str:
    raw = client.cookies.get("refresh_token")
    assert raw
    return raw


def test_refresh_rotates_token(client, db, staff) -> None:
    login(client, staff.username)
    first = _raw_cookie(client)
    res = client.post("/api/v1/auth/refresh")
    assert res.status_code == 200 and res.json()["access_token"]
    assert _raw_cookie(client) != first


def test_refresh_reuse_revokes_family(client, db, staff) -> None:
    login(client, staff.username)
    first = _raw_cookie(client)
    client.post("/api/v1/auth/refresh")
    # replaying the old token kills the whole family, new token included
    assert client.post("/api/v1/auth/refresh", cookies={"refresh_token": first}).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/refresh", cookies={"refresh_token": _raw_cookie(client)}
        ).status_code
        == 401
    )


def test_refresh_requires_cookie(client) -> None:
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_rejects_cross_origin(client, db, staff) -> None:
    login(client, staff.username)
    res = client.post("/api/v1/auth/refresh", headers={"Origin": "http://evil.example"})
    assert res.status_code == 400


# --- logout / me ---


def test_logout_revokes_session(client, db, staff) -> None:
    res = login(client, staff.username)
    raw = client.cookies.get("refresh_token")
    h = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert client.post("/api/v1/auth/refresh", cookies={"refresh_token": raw}).status_code == 401


def test_me_requires_valid_bearer(client, db, staff) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = client.get("/api/v1/auth/me", headers={"Authorization": "***"})
    assert bad.status_code == 401
    good = client.get("/api/v1/auth/me", headers=auth_header(client, staff.username))
    assert good.status_code == 200
    assert good.json()["username"] == staff.username


# --- password change gate & flow ---


def test_must_change_password_gates_business_routes(client, db, roles) -> None:
    user = fresh_user(db, roles["Staff"], must_change=True)
    res = login(client, user.username)
    token = res.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/users", headers=h).status_code == 403
    assert (
        client.get("/api/v1/users", headers=h).json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    )
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200  # gate-free


def test_change_password_flow(client, db, staff) -> None:
    h = auth_header(client, staff.username)
    weak = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": STRONG_PW, "new_password": "***"},
    )
    assert weak.status_code == 400 and weak.json()["error"]["details"]

    bad_current = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": "nope-nope-nope", "new_password": "***"},
    )
    assert bad_current.status_code == 401

    new_pw = "N3w-passw0rd!-x"
    # guarantee the old token's iat is outside the leeway window vs the
    # new password_changed_at timestamp
    time.sleep(2.2)
    res = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": STRONG_PW, "new_password": new_pw},
    )
    assert res.status_code == 200
    fresh_token = res.json()["access_token"]
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_token}"}
        ).status_code
        == 200
    )

    # old access token dies: its iat predates password_changed_at (2.2s gap)
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401

    # and the new password works, the old one does not
    assert login(client, staff.username, new_pw).status_code == 200
    assert login(client, staff.username, STRONG_PW).status_code == 401


def test_change_password_revokes_other_sessions(client, db, staff) -> None:
    login(client, staff.username)  # family A
    ra = client.cookies.get("refresh_token")
    client.cookies.clear()
    login(client, staff.username)  # family B (current)
    h = auth_header(client, staff.username)
    client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": STRONG_PW, "new_password": "An0ther-pass-~"},
    )
    assert client.post("/api/v1/auth/refresh", cookies={"refresh_token": ra}).status_code == 401
