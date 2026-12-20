from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import AuditLog, ConsumerUnit, User, UserRole
from scripts.anonymize_coop import synthetic_valid_cpf

OP_CPF = synthetic_valid_cpf("s1-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("s1-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


async def test_masked_phone_contact_audit_and_outage_workflow():
    login_rate_limiter.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        prod = User(
            cpf=PROD_CPF,
            full_name="Produtor Sprint1",
            phone="44999998899",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
        )
        op = User(
            cpf=OP_CPF,
            full_name="Operador Sprint1",
            phone="44000000001",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.OPERADOR_CERPA,
        )
        db.add_all([prod, op])
        await db.flush()
        unit = ConsumerUnit(
            user_id=prod.id,
            uc_code="UC-S1-1",
            property_name="Granja S1",
            region_feeder="TOLEDO",
        )
        db.add(unit)
        await db.commit()
        unit_id = unit.id

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        prod_login = await client.post(
            "/api/v1/auth/login", json={"cpf": PROD_CPF, "password": TEST_PASSWORD}
        )
        op_login = await client.post(
            "/api/v1/auth/login", json={"cpf": OP_CPF, "password": TEST_PASSWORD}
        )
        prod_hdr = {"Authorization": f"Bearer {prod_login.json()['access_token']}"}
        op_hdr = {"Authorization": f"Bearer {op_login.json()['access_token']}"}

        # Open outage
        opened = await client.post(
            "/api/v1/outages", headers=prod_hdr, json={"consumer_unit_id": unit_id}
        )
        assert opened.status_code == 201
        outage_id = opened.json()["id"]

        # Operator sees masked phone in ranking
        ranking = await client.get("/api/v1/dashboard/ranking", headers=op_hdr)
        assert ranking.status_code == 200
        assert ranking.json()["items"][0]["producer_phone"] == "••••-8899"

        # Producer blocked from contact endpoint; operator reveals phone with audit trail
        assert (
            await client.get(f"/api/v1/outages/{outage_id}/contact", headers=prod_hdr)
        ).status_code == 403
        contact = await client.get(f"/api/v1/outages/{outage_id}/contact", headers=op_hdr)
        assert contact.status_code == 200
        assert contact.json()["producer_phone"] == "44999998899"

        # Workflow: OPEN -> ASSUMED -> DISPATCHED -> RESOLVED (reason required) -> 409 -> REOPENED
        assumed = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "ASSUMED"},
        )
        assert assumed.status_code == 200
        assert assumed.json()["status"] == "ASSUMED"
        assert assumed.json()["assigned_to_user_id"] is not None

        dispatched = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "DISPATCHED"},
        )
        assert dispatched.status_code == 200

        # Resolving without reason fails (422)
        bad_resolve = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "RESOLVED"},
        )
        assert bad_resolve.status_code == 422

        resolved = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "RESOLVED", "reason": "Religador fechado e linha normalizada"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["resolution_reason"] == "Religador fechado e linha normalizada"

        # Double resolve blocked (409)
        double_res = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "RESOLVED", "reason": "Duplicado"},
        )
        assert double_res.status_code == 409

        # Reopen requires reason (422 without, 200 with)
        assert (
            await client.patch(
                f"/api/v1/outages/{outage_id}/status",
                headers=op_hdr,
                json={"status": "REOPENED"},
            )
        ).status_code == 422
        reopened = await client.patch(
            f"/api/v1/outages/{outage_id}/status",
            headers=op_hdr,
            json={"status": "REOPENED", "reason": "Queda retornou apos 10 minutos"},
        )
        assert reopened.status_code == 200
        assert reopened.json()["status"] == "REOPENED"

    async with session_factory() as db:
        contact_logs = (
            await db.execute(select(AuditLog).where(AuditLog.action == "OUTAGE_CONTACT_VIEWED"))
        ).scalars().all()
        assert len(contact_logs) == 1

    await engine.dispose()
