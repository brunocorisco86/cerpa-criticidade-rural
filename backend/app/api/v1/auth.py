from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit
from app.core.rate_limit import login_rate_limiter
from app.core.rbac import get_current_user
from app.core.security import decode_token, hash_jti, verify_password
from app.core.telemetry import telemetry
from app.db.session import get_db
from app.models.entities import User, UserSession
from app.schemas.api import LoginRequest, RefreshRequest, TokenResponse, UserOut
from app.services.session_service import (
    is_session_expired,
    issue_session_tokens,
    revoke_all_user_sessions,
    revoke_session_by_jti,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(f"login:{client_ip}:{payload.cpf}")
    result = await db.execute(select(User).where(User.cpf == payload.cpf))
    user = result.scalar_one_or_none()

    # Keep error message indistinguishable for unknown CPF, inactive user or wrong password.
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        telemetry.login_errors_total += 1
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="CPF ou senha inválidos.",
        )

    tokens = await issue_session_tokens(db, user)
    await record_audit(
        db,
        actor_user_id=user.id,
        action="AUTH_LOGIN",
        resource_type="user",
        resource_id=user.id,
        details={"role": user.role.value},
    )
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    try:
        token_data = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(token_data.get("sub", ""))
        jti = str(token_data.get("jti") or "")
        if not jti:
            raise ValueError("Missing jti")
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de renovação inválido ou expirado.",
        ) from None

    session = (
        await db.execute(select(UserSession).where(UserSession.jti_hash == hash_jti(jti)))
    ).scalar_one_or_none()
    if session is None or session.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de renovação inválido ou expirado.",
        )

    # Reuse detection: presenting an already-revoked refresh token compromises the user's family.
    if session.revoked_at is not None:
        revoked_count = await revoke_all_user_sessions(db, user_id)
        await record_audit(
            db,
            actor_user_id=user_id,
            action="AUTH_REFRESH_REUSE_DETECTED",
            resource_type="user_session",
            resource_id=session.id,
            details={"revoked_sessions": revoked_count},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão encerrada por segurança. Faça login novamente.",
        )

    if is_session_expired(session):
        session.revoked_at = datetime.now(UTC)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de renovação inválido ou expirado.",
        )

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        await revoke_all_user_sessions(db, user_id)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário inativo ou não encontrado.",
        )

    # Rotate refresh token atomically inside the same transaction
    now = datetime.now(UTC)
    session.revoked_at = now
    session.last_used_at = now
    tokens = await issue_session_tokens(db, user)
    await db.commit()
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> None:
    try:
        token_data = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(token_data.get("sub", ""))
        jti = str(token_data.get("jti") or "")
    except (jwt.PyJWTError, ValueError):
        return None

    if jti:
        revoked = await revoke_session_by_jti(db, jti)
        if revoked:
            await record_audit(
                db,
                actor_user_id=user_id,
                action="AUTH_LOGOUT",
                resource_type="user",
                resource_id=user_id,
                details={},
            )
            await db.commit()
    return None


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
