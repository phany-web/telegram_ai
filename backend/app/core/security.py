"""Security helpers: API-key encryption and admin password hashing.

* Provider API keys are encrypted with Fernet (AES-128-CBC + HMAC-SHA256).
  Only the backend can decrypt them; the admin dashboard only ever sees a mask.
* Admin passwords are hashed with Argon2id. Plaintext passwords are never stored.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class TokenError(ValueError):
    """Raised when a JWT access token is missing, invalid, or expired."""


class EncryptionNotConfiguredError(RuntimeError):
    """Raised when ENCRYPTION_KEY is missing."""


class DecryptionError(ValueError):
    """Raised when a ciphertext cannot be decrypted (wrong key or tampered data)."""


def generate_encryption_key() -> str:
    """Return a new random Fernet key (URL-safe base64, 44 characters)."""
    return Fernet.generate_key().decode()


def _fernet(key: str | None = None) -> Fernet:
    if key is None:
        secret = get_settings().encryption_key
        if secret is None:
            raise EncryptionNotConfiguredError(
                "ENCRYPTION_KEY is not set. Generate one with: python -m app.cli generate-key"
            )
        key = secret.get_secret_value()
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise EncryptionNotConfiguredError("ENCRYPTION_KEY is not a valid Fernet key") from exc


def encrypt_secret(plaintext: str, key: str | None = None) -> str:
    """Encrypt a secret (e.g. a provider API key) for storage in the database."""
    if not plaintext:
        raise ValueError("Cannot encrypt an empty secret")
    return _fernet(key).encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str, key: str | None = None) -> str:
    """Decrypt a value produced by `encrypt_secret`. Use only inside the backend."""
    try:
        return _fernet(key).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise DecryptionError("Could not decrypt secret: wrong ENCRYPTION_KEY or corrupted value") from exc


def mask_secret(plaintext: str, visible: int = 4) -> str:
    """Mask a secret for display, e.g. 'sk-abc…wxyz' -> '••••wxyz'."""
    if len(plaintext) <= visible * 2:
        return "•" * 8
    return "•" * 8 + plaintext[-visible:]


_password_hasher = PasswordHasher()  # Argon2id with library-recommended parameters


def hash_password(password: str) -> str:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long")
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with weaker parameters than the current defaults."""
    return _password_hasher.check_needs_rehash(password_hash)


def _jwt_secret() -> str:
    secret = get_settings().jwt_secret_key
    if secret is None:
        raise TokenError("JWT_SECRET_KEY is not configured")
    return secret.get_secret_value()


def create_access_token(admin_id: int, role: str, *, minutes: int | None = None) -> str:
    """Issue a short-lived signed JWT for an admin user."""
    settings = get_settings()
    ttl = minutes if minutes is not None else settings.jwt_access_token_minutes
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(admin_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify and decode a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired token") from exc
