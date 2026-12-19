import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import AuditLog, User, UserRole, UserSession
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("sess-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("sess-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("sess-prod", "pytest-salt")
UNKNOWN_CPF = synthetic_valid_cpf("sess-unknown", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


@pytest.fixture
async def session_env():
    login_rate_limiter.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        prod = User(
            cpf=PROD_CPF,
            full_name="Produtor Sessao",
            phone="00000000000",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
        )
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin Sessao",
                    phone="00000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador Sessao",
                    phone="00000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                prod,
            ]
        )
        await db.commit()
        prod_id = prod.id

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory, prod_id
    await engine.dispose()


async def test_login_errors_are_indistinguishable(session_env):
    client, _, _ = session_env
    unknown = await client.post(
        "/api/v1/auth/login", json={"cpf": UNKNOWN_CPF, "password": TEST_PASSWORD}
    )
    wrong_pw = await client.post(
        "/api/v1/auth/login", json={"cpf": PROD_CPF, "password": "WrongPassword99!"}
    )
    assert unknown.status_code == 401
    assert wrong_pw.status_code == 401
    assert unknown.json()["detail"] == wrong_pw.json()["detail"]


async def test_refresh_rotation_and_reuse_detection(session_env):
    client, session_factory, prod_id = session_env

    # Two concurrent sessions for same user
    s1 = await client.post("/api/v1/auth/login", json={"cpf": PROD_CPF, "password": TEST_PASSWORD})
    s2 = await client.post("/api/v1/auth/login", json={"cpf": PROD_CPF, "password": TEST_PASSWORD})
    assert s1.status_code == 200 and s2.status_code == 200
    rt1_old = s1.json()["refresh_token"]
    rt2 = s2.json()["refresh_token"]

    # Rotate session 1 -> returns brand new refresh token
    rot = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1_old})
    assert rot.status_code == 200
    rt1_new = rot.json()["refresh_token"]
    assert rt1_new != rt1_old

    # Reusing already-rotated rt1_old must fail AND revoke ALL active sessions (incl. rt1_new, rt2)
    reused = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1_old})
    assert reused.status_code == 401

    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1_new})
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    ).status_code == 401

    async with session_factory() as db:
        active = (
            await db.execute(
                select(UserSession).where(
                    UserSession.user_id == prod_id, UserSession.revoked_at.is_(None)
                )
            )
        ).scalars().all()
        assert active == []
        logs = (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "AUTH_REFRESH_REUSE_DETECTED")
            )
        ).scalars().all()
        assert len(logs) >= 1


async def test_logout_and_admin_revocation_on_password_or_deactivate(session_env):
    client, _, prod_id = session_env

    admin_login = await client.post(
        "/api/v1/auth/login", json={"cpf": ADMIN_CPF, "password": TEST_PASSWORD}
    )
    op_login = await client.post(
        "/api/v1/auth/login", json={"cpf": OP_CPF, "password": TEST_PASSWORD}
    )
    admin_hdr = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    op_hdr = {"Authorization": f"Bearer {op_login.json()['access_token']}"}

    # Logout revokes refresh token (idempotent)
    prod_s1 = await client.post(
        "/api/v1/auth/login", json={"cpf": PROD_CPF, "password": TEST_PASSWORD}
    )
    rt1 = prod_s1.json()["refresh_token"]
    out1 = await client.post("/api/v1/auth/logout", json={"refresh_token": rt1})
    out2 = await client.post("/api/v1/auth/logout", json={"refresh_token": rt1})
    assert out1.status_code == 204
    assert out2.status_code == 204
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    ).status_code == 401

    # Operator blocked from admin revoke-sessions
    assert (
        await client.post(f"/api/v1/admin/users/{prod_id}/revoke-sessions", headers=op_hdr)
    ).status_code == 403

    # Password change revokes active session
    prod_s2 = await client.post(
        "/api/v1/auth/login", json={"cpf": PROD_CPF, "password": TEST_PASSWORD}
    )
    rt2 = prod_s2.json()["refresh_token"]
    patch_pw = await client.patch(
        f"/api/v1/admin/users/{prod_id}",
        headers=admin_hdr,
        json={"password": "NewStrongPassword#2026"},
    )
    assert patch_pw.status_code == 200
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    ).status_code == 401

    # Deactivation revokes active session
    prod_s3 = await client.post(
        "/api/v1/auth/login", json={"cpf": PROD_CPF, "password": "NewStrongPassword#2026"}
    )
    rt3 = prod_s3.json()["refresh_token"]
    patch_off = await client.patch(
        f"/api/v1/admin/users/{prod_id}",
        headers=admin_hdr,
        json={"is_active": False},
    )
    assert patch_off.status_code == 200
    assert (
        await client.post("/api/v1/auth/refresh", json={"refresh_token": rt3})
    ).status_code == 401
