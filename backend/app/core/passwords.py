"""Password hashing and policy (FR-AUTH, REQUIREMENTS §8).

Argon2id via argon2-cffi defaults (OWASP-compliant parameters). Policy:
minimum 10 characters and not a common password. No composition rules.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # PasswordHasher defaults (Argon2id id=2), OWASP-compliant

MIN_PASSWORD_LENGTH = 10

# Short list of the most common weak passwords (case-insensitive).
_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password123",
        "passw0rd",
        "qwerty",
        "qwerty123",
        "123456",
        "12345678",
        "123456789",
        "1234567890",
        "admin123",
        "administrator",
        "letmein",
        "welcome",
        "welcome1",
        "iloveyou",
        "abc123",
        "monkey",
        "dragon",
        "football",
        "changeme",
        "inventory",
        "rahasia",
        "malang123",
        "qwertyuiop",
    }
)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def check_password_policy(password: str) -> list[str]:
    """Return a list of human-readable violations; empty means OK."""
    violations: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        violations.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if password.lower() in _COMMON_PASSWORDS:
        violations.append("Password is too common")
    if password.isdigit() or password.isalpha():
        violations.append("Password must mix letters and digits or symbols")
    return violations
