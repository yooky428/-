from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import TokenExpiredError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    digest = hash_password("correct-horse-battery-staple")
    assert digest != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", digest)
    assert not verify_password("wrong-password", digest)


def test_access_token_roundtrip() -> None:
    token, expires_in = create_access_token(user_id=42, token_version=3)
    claims = decode_access_token(token)
    assert claims.user_id == 42
    assert claims.token_version == 3
    assert claims.jti
    assert expires_in == get_settings().access_token_seconds
    assert claims.expires_at > datetime.now(UTC)


def test_tampered_token_rejected() -> None:
    token, _ = create_access_token(user_id=1, token_version=0)
    with pytest.raises(UnauthorizedError):
        decode_access_token(token + "x")


def test_expired_token_rejected() -> None:
    settings = get_settings()
    past = datetime.now(UTC) - timedelta(minutes=1)
    token = jwt.encode(
        {
            "sub": "1",
            "jti": "jti",
            "iat": int((past - timedelta(hours=1)).timestamp()),
            "exp": int(past.timestamp()),
            "type": "access",
            "ver": 0,
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenExpiredError):
        decode_access_token(token)


def test_refresh_token_is_opaque_and_hashed() -> None:
    token = generate_refresh_token()
    assert len(token) > 40
    digest = hash_refresh_token(token)
    assert digest != token
    assert len(digest) == 64
