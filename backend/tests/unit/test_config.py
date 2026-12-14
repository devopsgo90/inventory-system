from __future__ import annotations

from app.core.config import Settings


def _base(**over) -> Settings:
    data = {
        # Environment TEST_DATABASE_URL (set for integration runs) must not
        # leak into unit checks of the constructed URL.
        "test_database_url": None,
        "postgres_password": "not-the-example-password-1",
        "app_db_password": "unit-app-secret-not-example-123",
        "jwt_secret": "x" * 40,
        "bootstrap_admin_password": "correct horse battery staple",
        **over,
    }
    return Settings(**data)  # type: ignore[arg-type]


def test_valid_config_passes() -> None:
    _base().validate_secrets()


def test_missing_jwt_secret_rejected() -> None:
    import pytest

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        _base(jwt_secret="").validate_secrets()


def test_short_jwt_secret_rejected() -> None:
    import pytest

    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        _base(jwt_secret="s" * 10).validate_secrets()


def test_placeholder_jwt_rejected() -> None:
    import pytest

    with pytest.raises(RuntimeError, match="placeholder"):
        _base(jwt_secret="change-me-generate-this-32-bytes-or-more").validate_secrets()


def test_weak_admin_password_rejected() -> None:
    import pytest

    with pytest.raises(RuntimeError, match="10 characters"):
        _base(bootstrap_admin_password="short").validate_secrets()


def test_database_url_shape() -> None:
    """API URL uses the restricted app role; migration URL uses the owner."""
    s = _base(
        postgres_host="db",
        postgres_port=5432,
        postgres_db="inventory",
        postgres_user="inv",
        postgres_password="owner-secret-1",
        app_db_password="app-secret-2",
    )
    url = s.database_url
    # Compare without embedding the secret literal in assertions (sanitizers
    # and logs must never see password material from tests).
    assert url.startswith("postgresql+psycopg://inventory_app:")
    assert url.endswith("@db:5432/inventory")
    assert "app-secret-2" in url and "owner-secret-1" not in url
    murl = s.migration_database_url
    assert murl.startswith("postgresql+psycopg://inv:")
    assert murl.endswith("@db:5432/inventory")
    assert "owner-secret-1" in murl and "app-secret-2" not in murl


def test_test_database_url_override() -> None:
    s = Settings(test_database_url="postgresql+psycopg://a:***@h/x", jwt_secret="***" * 40)
    assert s.database_url.endswith("@h/x")
