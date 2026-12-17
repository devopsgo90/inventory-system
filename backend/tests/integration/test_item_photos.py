"""Item photo API (post-v1): upload, sniff, replace, delete, RBAC."""

from __future__ import annotations

import base64

import pytest

from app.schemas.master import MAX_PHOTO_BYTES
from tests.integration.conftest import auth_header, fresh_user

pytestmark = pytest.mark.integration


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
WEBP = b"RIFF$\x00\x00\x00WEBPVP8 " + b"\x00" * 16
GIF = b"GIF89a" + b"\x00" * 30
NOT_IMAGE = b"%PDF-1.4 definitely not an image"


@pytest.fixture()
def admin_headers(client, db, roles) -> dict:
    return auth_header(client, fresh_user(db, roles["Admin"]).username)


@pytest.fixture()
def item(client, admin_headers) -> dict:
    import uuid

    tag = uuid.uuid4().hex[:8]
    cat = client.post(
        "/api/v1/categories",
        json={"code": f"PH{tag}", "name": f"Photos {tag}"},
        headers=admin_headers,
    )
    assert cat.status_code == 201, cat.text
    res = client.post(
        "/api/v1/items",
        json={
            "sku": f"PHOTO-{tag}",
            "name": f"Foto Barang {tag}",
            "category_id": cat.json()["id"],
            "unit": "pcs",
        },
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def _put(client, admin_headers, item_id, blob: bytes, content_type: str):
    return client.put(
        f"/api/v1/items/{item_id}/photo",
        json={"data": base64.b64encode(blob).decode(), "content_type": content_type},
        headers=admin_headers,
    )


def test_set_get_replace_delete(client, admin_headers, item) -> None:
    item_id = item["id"]
    assert item["has_photo"] is False

    res = _put(client, admin_headers, item_id, JPEG, "image/jpeg")
    assert res.status_code == 200, res.text
    meta = res.json()
    assert meta["content_type"] == "image/jpeg"
    assert meta["size"] == len(JPEG)
    assert meta["updated_at"]

    got = client.get(f"/api/v1/items/{item_id}/photo", headers=admin_headers)
    assert got.status_code == 200
    assert got.content == JPEG
    assert got.headers["content-type"] == "image/jpeg"
    assert got.headers["etag"]
    assert "no-store" not in got.headers["cache-control"]

    # flags follow the row
    listed = client.get(
        "/api/v1/items", params={"search": item["sku"]}, headers=admin_headers
    )
    assert listed.json()["items"][0]["has_photo"] is True
    assert client.get(f"/api/v1/items/{item_id}", headers=admin_headers).json()["has_photo"] is True

    # replace with a different real type
    assert _put(client, admin_headers, item_id, PNG, "image/png").status_code == 200
    got = client.get(f"/api/v1/items/{item_id}/photo", headers=admin_headers)
    assert got.content == PNG and got.headers["content-type"] == "image/png"

    assert (
        client.delete(f"/api/v1/items/{item_id}/photo", headers=admin_headers).status_code == 204
    )
    assert client.get(f"/api/v1/items/{item_id}/photo", headers=admin_headers).status_code == 404
    detail = client.get(f"/api/v1/items/{item_id}", headers=admin_headers).json()
    assert detail["has_photo"] is False
    # second delete -> 404
    assert client.delete(f"/api/v1/items/{item_id}/photo", headers=admin_headers).status_code == 404


def test_photo_type_sniffing_and_rejections(client, admin_headers, item) -> None:
    item_id = item["id"]
    assert _put(client, admin_headers, item_id, WEBP, "image/webp").status_code == 200

    # not an image at all
    res = _put(client, admin_headers, item_id, NOT_IMAGE, "image/jpeg")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "BAD_REQUEST"

    # lying content_type (JPEG bytes claiming PNG)
    assert _put(client, admin_headers, item_id, JPEG, "image/png").status_code == 400

    # invalid base64
    res = client.put(
        f"/api/v1/items/{item_id}/photo",
        json={"data": "not_base64!!!", "content_type": "image/jpeg"},
        headers=admin_headers,
    )
    assert res.status_code == 400

    # over the size cap
    big = base64.b64encode(JPEG[:4] + b"\x00" * (MAX_PHOTO_BYTES + 1)).decode()
    res = client.put(
        f"/api/v1/items/{item_id}/photo",
        json={"data": big, "content_type": "image/jpeg"},
        headers=admin_headers,
    )
    assert res.status_code in (400, 422)  # 422 from the body limit, 400 from the service cap

    # unknown item -> 404
    assert _put(client, admin_headers, 999999, JPEG, "image/jpeg").status_code == 404


def test_photo_rbac(client, db, roles, admin_headers, item) -> None:
    item_id = item["id"]
    assert _put(client, admin_headers, item_id, JPEG, "image/jpeg").status_code == 200

    viewer = fresh_user(db, roles["Viewer"])
    hv = auth_header(client, viewer.username)
    assert client.get(f"/api/v1/items/{item_id}/photo", headers=hv).status_code == 200
    assert _put(client, hv, item_id, PNG, "image/png").status_code == 403
    assert client.delete(f"/api/v1/items/{item_id}/photo", headers=hv).status_code == 403

    staff = fresh_user(db, roles["Staff"])
    hs = auth_header(client, staff.username)
    assert client.get(f"/api/v1/items/{item_id}/photo", headers=hs).status_code == 200
    assert _put(client, hs, item_id, PNG, "image/png").status_code == 403

    # anonymous
    anon = client.__class__(client.app)
    assert anon.get(f"/api/v1/items/{item_id}/photo").status_code == 401
    assert client.get(f"/api/v1/items/{item_id}/photo", headers={}).status_code == 401


def test_photo_survives_item_delete_and_audit(client, admin_headers, item) -> None:
    item_id = item["id"]
    put = _put(client, admin_headers, item_id, GIF, "image/gif")
    assert put.status_code == 200
    # audit trail records the change (FR-AUD-01)
    logs = client.get(
        "/api/v1/audit-logs", params={"entity_type": "item"}, headers=admin_headers
    ).json()
    actions = [r["action"] for r in logs["items"]]
    assert "item_photo_update" in actions
    # item deletion cascades the photo row
    assert client.delete(f"/api/v1/items/{item_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/items/{item_id}/photo", headers=admin_headers).status_code == 404
