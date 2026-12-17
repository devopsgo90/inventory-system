"""Users & roles API behaviour (T-209, T-210, T-212 RBAC matrix)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import STRONG_PW, auth_header, fresh_user, login

pytestmark = pytest.mark.integration


@pytest.fixture()
def admin_user(db, roles) -> str:
    user = fresh_user(db, roles["Admin"])
    return user.username


@pytest.fixture()
def admin_client(client, admin_user) -> TestClient:
    client.headers.update(auth_header(client, admin_user))
    return client


def _create(admin_client: TestClient, role_id: int, **over) -> dict:
    import uuid

    payload = {
        "username": f"u{uuid.uuid4().hex[:11]}",
        "full_name": "Created One",
        "password": STRONG_PW,
        "role_id": role_id,
        **over,
    }
    res = admin_client.post("/api/v1/users", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


# --- users ---


def test_create_user_requires_role_and_no_password_leak(admin_client) -> None:
    res = admin_client.post(
        "/api/v1/users",
        json={"username": "noperm", "full_name": "X", "password": STRONG_PW, "role_id": 99999},
    )
    assert res.status_code == 400

    role = admin_client.get("/api/v1/roles").json()["items"][0]["id"]
    body = _create(admin_client, role)
    assert not {"password", "password_hash"} & set(body)  # never serialized back
    assert body["must_change_password"] is True


def test_duplicate_username_conflicts(admin_client) -> None:
    role = admin_client.get("/api/v1/roles").json()["items"][0]["id"]
    body = _create(admin_client, role)
    dup = admin_client.post(
        "/api/v1/users",
        json={
            "username": body["username"],
            "full_name": "Copy",
            "password": STRONG_PW,
            "role_id": role,
        },
    )
    assert dup.status_code == 409


def test_username_is_free_text(admin_client, client) -> None:
    # Relaxed rule: 1-50 chars, no character classes; surrounding
    # whitespace is stripped; uniqueness is case-insensitive (citext);
    # the stored name must work on login as typed.
    role = admin_client.get("/api/v1/roles").json()["items"][0]["id"]
    body = _create(admin_client, role, username="  Rudi Opsi  ")
    assert body["username"] == "Rudi Opsi"
    dup = admin_client.post(
        "/api/v1/users",
        json={
            "username": "RUDI OPSI",
            "full_name": "Copy",
            "password": STRONG_PW,
            "role_id": role,
        },
    )
    assert dup.status_code == 409
    assert login(client, "Rudi Opsi").status_code == 200


def test_weak_password_rejected_with_details(admin_client) -> None:
    role = admin_client.get("/api/v1/roles").json()["items"][0]["id"]
    res = admin_client.post(
        "/api/v1/users",
        json={"username": "weakpass", "full_name": "X", "password": "***", "role_id": role},
    )
    assert res.status_code == 400
    assert res.json()["error"]["details"]


def test_list_filter_search_and_paging(admin_client) -> None:
    role = admin_client.get("/api/v1/roles").json()["items"][0]["id"]
    created = _create(admin_client, role, full_name="Needle Person")
    res = admin_client.get("/api/v1/users", params={"search": "needle per"})
    assert res.status_code == 200
    names = [i["username"] for i in res.json()["items"]]
    assert created["username"] in names

    page = admin_client.get("/api/v1/users", params={"page_size": 1})
    assert page.status_code == 200 and len(page.json()["items"]) == 1
    assert page.json()["total"] >= 1

    weird = admin_client.get("/api/v1/users", params={"sort": "id; DROP TABLE users"})
    assert weird.status_code == 200  # unknown sort falls back to default


def test_self_protections(admin_client) -> None:
    me = admin_client.get("/api/v1/auth/me").json()
    own = admin_client.get(f"/api/v1/users/{me['id']}").json()
    assert own["username"] == me["username"]
    off = admin_client.patch(f"/api/v1/users/{me['id']}", json={"is_active": False})
    assert off.status_code == 400


def test_reset_password_forces_change_and_kills_sessions(admin_client, client, db, roles) -> None:
    user = fresh_user(db, roles["Staff"])
    login(client, user.username)
    raw = client.cookies.get("refresh_token")
    client.cookies.clear()

    res = admin_client.post(
        f"/api/v1/users/{user.id}/reset-password", json={"password": "Ev3n-str0nger~"}
    )
    assert res.status_code == 204
    assert client.post("/api/v1/auth/refresh", cookies={"refresh_token": raw}).status_code == 401
    assert login(client, user.username).status_code == 401  # old pw dead
    ok = login(client, user.username, "Ev3n-str0nger~")
    assert ok.status_code == 200 and ok.json()["user"]["must_change_password"]


# --- roles ---


def test_permissions_catalogue_and_role_crud(admin_client) -> None:
    perms = admin_client.get("/api/v1/permissions")
    assert perms.status_code == 200
    codes = [p["code"] for p in perms.json()]
    assert "user:manage" in codes and "audit:view" in codes

    created = admin_client.post(
        "/api/v1/roles",
        json={
            "name": "Reports",
            "description": "read + export",
            "permission_codes": ["dashboard:view", "report:export"],
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]

    bad = admin_client.post(
        "/api/v1/roles", json={"name": "Bogus", "permission_codes": ["not:a:code"]}
    )
    assert bad.status_code == 400

    patched = admin_client.patch(
        f"/api/v1/roles/{rid}", json={"permission_codes": ["dashboard:view"]}
    )
    assert patched.json()["permissions"] == ["dashboard:view"]

    assert admin_client.delete(f"/api/v1/roles/{rid}").status_code == 204
    assert admin_client.get(f"/api/v1/roles/{rid}").status_code == 404


def test_admin_role_immutable_and_system_roles_protected(admin_client) -> None:
    items = admin_client.get("/api/v1/roles").json()["items"]
    admin_role = next(r for r in items if r["name"] == "Admin")
    viewer = next(r for r in items if r["name"] == "Viewer")

    patch_admin = admin_client.patch(
        f"/api/v1/roles/{admin_role['id']}", json={"description": "hijack"}
    )
    assert patch_admin.status_code == 403
    del_admin = admin_client.delete(f"/api/v1/roles/{admin_role['id']}")
    assert del_admin.status_code in (400, 403)

    del_viewer = admin_client.delete(f"/api/v1/roles/{viewer['id']}")
    assert del_viewer.status_code == 400  # system role


def test_role_in_use_cannot_be_deleted(admin_client, db, roles) -> None:
    # Staff is a *system* role (400 path); in-use needs a custom role with users
    created = admin_client.post(
        "/api/v1/roles", json={"name": "TempKeep", "permission_codes": ["dashboard:view"]}
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    _create(admin_client, rid)  # one user assigned -> cannot delete
    res = admin_client.delete(f"/api/v1/roles/{rid}")
    assert res.status_code == 409


# --- RBAC matrix ---


def test_role_matrix_401_403(client, db, roles, admin_user) -> None:
    # unauthenticated
    assert client.get("/api/v1/users").status_code == 401
    assert client.get("/api/v1/roles").status_code == 401
    assert client.get("/api/v1/permissions").status_code == 401

    # viewer: read-only roles list allowed? (needs user:manage OR role:manage -> no)
    viewer = fresh_user(db, roles["Viewer"])
    h = auth_header(client, viewer.username)
    assert client.get("/api/v1/users", headers=h).status_code == 403
    assert client.get("/api/v1/roles", headers=h).status_code == 403

    # staff: still no user management
    staff = fresh_user(db, roles["Staff"])
    hs = auth_header(client, staff.username)
    assert client.get("/api/v1/users", headers=hs).status_code == 403
    assert (
        client.post(
            "/api/v1/roles", headers=hs, json={"name": "Nope", "permission_codes": []}
        ).status_code
        == 403
    )

    # manager: per the seeded matrix, Manager has no user/role management
    mgr = fresh_user(db, roles["Manager"])
    hm = auth_header(client, mgr.username)
    assert client.get("/api/v1/roles", headers=hm).status_code == 403
    assert (
        client.post(
            "/api/v1/roles", headers=hm, json={"name": "Denied", "permission_codes": []}
        ).status_code
        == 403
    )

    # admin: everything here
    ha = auth_header(client, admin_user)
    assert client.get("/api/v1/users", headers=ha).status_code == 200
