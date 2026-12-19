import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import ConsumerUnit, User, UserRole
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("mdm-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("mdm-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("mdm-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


@pytest.fixture
async def mdm_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        prod = User(
            cpf=PROD_CPF,
            full_name="Produtor MDM",
            phone="00000000000",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
            external_id="ANON-1",
        )
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin MDM",
                    phone="00000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador MDM",
                    phone="00000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                prod,
            ]
        )
        await db.flush()
        db.add_all(
            [
                ConsumerUnit(
                    user_id=prod.id,
                    uc_code="UC-MDM-1",
                    property_name="Sitio Sem GPS",
                    region_feeder=None,
                    latitude=None,
                    longitude=None,
                ),
                ConsumerUnit(
                    user_id=prod.id,
                    uc_code="UC-MDM-2",
                    property_name="Sitio Completo",
                    region_feeder="TOLEDO",
                    latitude=-24.74,
                    longitude=-53.63,
                ),
            ]
        )
        await db.commit()

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    await engine.dispose()


async def _login(client: AsyncClient, cpf: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"cpf": cpf, "password": TEST_PASSWORD})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_mdm_rbac_and_summary(mdm_client: AsyncClient):
    op = await _login(mdm_client, OP_CPF)
    admin = await _login(mdm_client, ADMIN_CPF)

    assert (await mdm_client.get("/api/v1/admin/mdm/summary", headers=op)).status_code == 403
    assert (await mdm_client.get("/api/v1/admin/mdm/producers", headers=op)).status_code == 403

    summary = await mdm_client.get("/api/v1/admin/mdm/summary", headers=admin)
    assert summary.status_code == 200
    body = summary.json()
    assert body["total_producers"] == 1
    assert body["total_units"] == 2
    assert body["units_missing_gps"] == 1
    assert body["units_missing_feeder"] == 1

    units = await mdm_client.get("/api/v1/admin/mdm/units?missing_gps_only=true", headers=admin)
    assert units.status_code == 200
    assert len(units.json()) == 1
    assert units.json()[0]["uc_code"] == "UC-MDM-1"
