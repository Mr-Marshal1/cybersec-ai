"""Модульні тести криптографічних функцій."""
from datetime import timedelta

import jwt

from app.config import settings
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_hash_is_not_plain_password_and_verifies():
    password_hash = hash_password("S3cure-pass-123")
    assert password_hash != "S3cure-pass-123"
    assert password_hash.startswith("$argon2")
    assert verify_password("S3cure-pass-123", password_hash)
    assert not verify_password("wrong-password", password_hash)


def test_same_password_gives_different_hashes_because_of_salt():
    assert hash_password("S3cure-pass-123") != hash_password("S3cure-pass-123")


def test_verify_with_garbage_hash_returns_false():
    assert verify_password("anything", "not-a-valid-hash") is False


def test_token_roundtrip():
    token = create_access_token(42)
    assert decode_access_token(token) == 42


def test_expired_token_is_rejected():
    token = create_access_token(42, expires_delta=timedelta(seconds=-10))
    assert decode_access_token(token) is None


def test_tampered_token_is_rejected():
    token = create_access_token(42)
    header, payload, _signature = token.split(".")
    assert decode_access_token(f"{header}.{payload}.AAAA") is None


def test_token_signed_with_other_secret_is_rejected():
    forged = jwt.encode({"sub": "1", "exp": 9999999999}, "another-secret-key-0123456789-abcdef", algorithm="HS256")
    assert decode_access_token(forged) is None


def test_token_with_non_numeric_subject_is_rejected():
    token = jwt.encode({"sub": "abc", "exp": 9999999999}, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    assert decode_access_token(token) is None
