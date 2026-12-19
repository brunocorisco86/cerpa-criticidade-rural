import hashlib
import hmac
import secrets
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.entities import IntegrationApiKey


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, key_prefix, sha256_hash)."""
    raw = f"crp_{secrets.token_urlsafe(32)}"
    return raw, raw[:12], hash_api_key(raw)


def hash_api_key(plaintext_key: str) -> str:
    return hashlib.sha256(plaintext_key.encode("utf-8")).hexdigest()


def require_api_key(required_scope: str) -> Callable:
    async def _checker(
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
        db: AsyncSession = Depends(get_db),
    ) -> IntegrationApiKey:
        if not x_api_key or len(x_api_key) < 12:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API Key ausente ou inválida.",
            )
        prefix = x_api_key[:12]
        provided_hash = hash_api_key(x_api_key)

        candidates = (
            await db.execute(
                select(IntegrationApiKey).where(
                    IntegrationApiKey.key_prefix == prefix,
                    IntegrationApiKey.is_active.is_(True),
                )
            )
        ).scalars().all()

        matched: IntegrationApiKey | None = None
        for candidate in candidates:
            if hmac.compare_digest(candidate.key_hash, provided_hash):
                matched = candidate
                break

        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API Key inválida ou revogada.",
            )

        now = datetime.now(UTC)
        if matched.expires_at is not None:
            exp = (
                matched.expires_at
                if matched.expires_at.tzinfo is not None
                else matched.expires_at.replace(tzinfo=UTC)
            )
            if exp < now:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="API Key expirada.",
                )

        if required_scope not in (matched.scopes_json or []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Escopo insuficiente para esta operação.",
            )

        matched.last_used_at = now
        await db.commit()
        return matched

    return _checker
