"""Persisted refresh-token session lifecycle (rotation, revocation, reuse detection)."""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, create_refresh_token_with_meta, hash_jti
from app.models.entities import User, UserSession
from app.schemas.api import TokenResponse


def _ensure_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


async def issue_session_tokens(db: AsyncSession, user: User) -> TokenResponse:
    """Create a persisted refresh session and return a fresh access + refresh pair."""
    refresh_token, jti, expires_at = create_refresh_token_with_meta(user.id, user.role.value)
    session = UserSession(
        user_id=user.id,
        jti_hash=hash_jti(jti),
        expires_at=expires_at,
        last_used_at=datetime.now(UTC),
    )
    db.add(session)
    await db.flush()
    return TokenResponse(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=refresh_token,
        role=user.role,
        full_name=user.full_name,
        user_id=user.id,
    )


async def revoke_all_user_sessions(db: AsyncSession, user_id: int) -> int:
    """Revoke every active refresh session belonging to a user."""
    now = datetime.now(UTC)
    result = await db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


async def revoke_session_by_jti(db: AsyncSession, jti: str) -> bool:
    """Mark a single refresh session as revoked if active."""
    session = (
        await db.execute(select(UserSession).where(UserSession.jti_hash == hash_jti(jti)))
    ).scalar_one_or_none()
    if session is None or session.revoked_at is not None:
        return False
    session.revoked_at = datetime.now(UTC)
    return True


def is_session_expired(session: UserSession, now: datetime | None = None) -> bool:
    ref = now or datetime.now(UTC)
    return _ensure_utc(session.expires_at) <= ref
