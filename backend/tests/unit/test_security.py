"""Unit tests for Argon2id password hashing, JWT lifecycle, and opaque tokens."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from app.auth.security import (
    TokenValidationError,
    constant_time_equals,
    create_access_token,
    decode_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.core.config import Settings
from pydantic import ValidationError

TEST_SECRET = "test-secret-key-at-least-thirty-two-chars-long-0123456789"


def _settings() -> Settings:
    return Settings(
        app_env="test",
        jwt_secret_key=TEST_SECRET,
        jwt_access_token_expire_minutes=15,
        cookie_secure=True,
    )


def test_argon2id_hash_and_verify() -> None:
    hashed = hash_password("StrongLegalPassword!123")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongLegalPassword!123", hashed) is True
    assert verify_password("WrongPassword!123", hashed) is False
    assert verify_password("anything", "not-a-valid-hash") is False


def test_opaque_token_entropy_and_sha256_hash() -> None:
    t1 = generate_opaque_token()
    t2 = generate_opaque_token()
    assert t1 != t2
    h1 = hash_opaque_token(t1)
    assert len(h1) == 64
    assert h1 != t1
    assert constant_time_equals(h1, hash_opaque_token(t1)) is True
    assert constant_time_equals(generate_csrf_token(), generate_csrf_token()) is False


def test_access_token_roundtrip() -> None:
    cfg = _settings()
    uid = uuid.uuid4()
    token, expires_in = create_access_token(
        user_id=uid,
        tenant_id=uid,
        roles=["student"],
        token_version=1,
        settings=cfg,
    )
    assert expires_in == 900
    claims = decode_access_token(token, cfg)
    assert claims.user_id == uid
    assert claims.tenant_id == uid
    assert claims.roles == ["student"]
    assert claims.token_version == 1


def test_expired_access_token_rejected() -> None:
    cfg = _settings()
    now = datetime.now(UTC)
    uid = uuid.uuid4()
    expired = jwt.encode(
        {
            "sub": str(uid),
            "tenant_id": str(uid),
            "roles": ["student"],
            "token_version": 1,
            "type": "access",
            "jti": uuid.uuid4().hex,
            "iss": cfg.jwt_issuer,
            "aud": cfg.jwt_audience,
            "iat": int((now - timedelta(minutes=20)).timestamp()),
            "exp": int((now - timedelta(minutes=5)).timestamp()),
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenValidationError, match="token_expired"):
        decode_access_token(expired, cfg)


def test_tampered_access_token_rejected() -> None:
    cfg = _settings()
    uid = uuid.uuid4()
    token, _ = create_access_token(
        user_id=uid,
        tenant_id=uid,
        roles=["student"],
        token_version=1,
        settings=cfg,
    )
    other_cfg = Settings(app_env="test", jwt_secret_key="different-secret-" * 3)
    with pytest.raises(TokenValidationError, match="token_invalid"):
        decode_access_token(token, other_cfg)


def test_wrong_token_type_rejected() -> None:
    cfg = _settings()
    now = datetime.now(UTC)
    uid = uuid.uuid4()
    bad = jwt.encode(
        {
            "sub": str(uid),
            "tenant_id": str(uid),
            "roles": ["admin"],
            "token_version": 1,
            "type": "refresh",
            "jti": uuid.uuid4().hex,
            "iss": cfg.jwt_issuer,
            "aud": cfg.jwt_audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenValidationError, match="invalid_token_type"):
        decode_access_token(bad, cfg)


def test_short_jwt_secret_rejected() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(app_env="test", jwt_secret_key="too-short")


def test_production_requires_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="mandatory in staging/production"):
        Settings(
            app_env="production",
            jwt_secret_key="",
            cors_allowed_origins=["https://nyvanta.example"],
        )


def test_production_rejects_placeholder_secret_and_insecure_flags() -> None:
    with pytest.raises(ValidationError, match="non-placeholder"):
        Settings(
            app_env="production",
            jwt_secret_key="CHANGE_ME_GENERATE_AT_LEAST_32_RANDOM_CHARS",
            cors_allowed_origins=["https://nyvanta.example"],
        )
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            app_env="production",
            jwt_secret_key=TEST_SECRET,
            cookie_secure=False,
            cors_allowed_origins=["https://nyvanta.example"],
        )


def test_empty_jti_rejected() -> None:
    cfg = _settings()
    now = datetime.now(UTC)
    uid = uuid.uuid4()
    bad = jwt.encode(
        {
            "sub": str(uid),
            "tenant_id": str(uid),
            "roles": ["student"],
            "token_version": 1,
            "type": "access",
            "jti": "   ",
            "iss": cfg.jwt_issuer,
            "aud": cfg.jwt_audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenValidationError, match="invalid_jti_claim"):
        decode_access_token(bad, cfg)
