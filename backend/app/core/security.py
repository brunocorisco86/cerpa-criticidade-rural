import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

# Tuned Argon2id parameters for low-memory containers (<= 128MB RAM)
# Still strong while avoiding OOM spikes under concurrent logins.
_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


def normalize_cpf(raw_cpf: str) -> str:
    """Strip formatting and return only digits from a CPF string."""
    return re.sub(r"\D", "", raw_cpf or "")


def is_valid_cpf(raw_cpf: str) -> bool:
    """Validate Brazilian CPF (11 digits and valid check digits)."""
    cpf = normalize_cpf(raw_cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False

    for check_pos in (9, 10):
        total = sum(int(cpf[i]) * (check_pos + 1 - i) for i in range(check_pos))
        digit = (total * 10) % 11
        if digit == 10:
            digit = 0
        if digit != int(cpf[check_pos]):
            return False
    return True


def hash_password(plain_password: str) -> str:
    return _ph.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, plain_password)
    except (VerifyMismatchError, ValueError):
        return False


def hash_jti(jti: str) -> str:
    return hashlib.sha256(jti.encode("utf-8")).hexdigest()


def create_token(
    subject: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    jti: str | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if jti is not None:
        payload["jti"] = jti
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: int, role: str) -> str:
    settings = get_settings()
    return create_token(
        subject=str(user_id),
        role=role,
        token_type="access",
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token_with_meta(user_id: int, role: str) -> tuple[str, str, datetime]:
    settings = get_settings()
    jti = secrets.token_urlsafe(24)
    delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    expires_at = datetime.now(UTC) + delta
    token = create_token(
        subject=str(user_id),
        role=role,
        token_type="refresh",
        expires_delta=delta,
        jti=jti,
    )
    return token, jti, expires_at


def create_refresh_token(user_id: int, role: str) -> str:
    token, _, _ = create_refresh_token_with_meta(user_id, role)
    return token


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Invalid token type")
    return payload
