import pytest

from app.core.security import (
    DecryptionError,
    decrypt_secret,
    encrypt_secret,
    generate_encryption_key,
    hash_password,
    mask_secret,
    verify_password,
)


def test_encrypt_decrypt_roundtrip():
    key = generate_encryption_key()
    ciphertext = encrypt_secret("sk-test-123456789", key=key)
    assert "sk-test" not in ciphertext
    assert decrypt_secret(ciphertext, key=key) == "sk-test-123456789"


def test_encryption_is_randomized():
    key = generate_encryption_key()
    assert encrypt_secret("same", key=key) != encrypt_secret("same", key=key)


def test_decrypt_with_wrong_key_fails():
    ciphertext = encrypt_secret("secret", key=generate_encryption_key())
    with pytest.raises(DecryptionError):
        decrypt_secret(ciphertext, key=generate_encryption_key())


def test_tampered_ciphertext_fails():
    key = generate_encryption_key()
    ciphertext = encrypt_secret("secret", key=key)
    tampered = ciphertext[:-5] + ("A" if ciphertext[-5] != "A" else "B") + ciphertext[-4:]
    with pytest.raises(DecryptionError):
        decrypt_secret(tampered, key=key)


def test_empty_secret_rejected():
    with pytest.raises(ValueError):
        encrypt_secret("", key=generate_encryption_key())


def test_mask_secret_shows_only_last_chars():
    masked = mask_secret("sk-abcdefghijklmnop")
    assert masked.endswith("mnop")
    assert "abcdef" not in masked
    assert mask_secret("short") == "•" * 8


def test_password_hash_and_verify():
    hashed = hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong password!", hashed)


def test_verify_against_garbage_hash_returns_false():
    assert not verify_password("anything12345", "not-a-hash")


def test_short_password_rejected():
    with pytest.raises(ValueError):
        hash_password("short")
