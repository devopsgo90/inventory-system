from __future__ import annotations

from app.core.passwords import (
    check_password_policy,
    hash_password,
    needs_rehash,
    verify_password,
)


def test_hash_and_verify_roundtrip() -> None:
    h = hash_password("sup3r-secret-passphrase")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "sup3r-secret-passphrase")
    assert not verify_password(h, "wrong-password")


def test_verify_does_not_raise_on_garbage_hash() -> None:
    assert verify_password("not-a-hash", "whatever") is False


def test_needs_rehash_false_for_fresh_hash() -> None:
    assert needs_rehash(hash_password("abc")) is False


def test_policy_rejects_short() -> None:
    assert check_password_policy("a1") != []


def test_policy_rejects_common() -> None:
    assert any("common" in m.lower() for m in check_password_policy("Password123"))


def test_policy_rejects_all_digits() -> None:
    assert any("mix" in m.lower() for m in check_password_policy("1234567890"))


def test_policy_accepts_strong() -> None:
    assert check_password_policy("corr3ct-h0rse-battery") == []
