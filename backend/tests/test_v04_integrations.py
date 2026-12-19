import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import (
    ActivityType,
    ConsumerUnit,
    ProductionStructure,
    StructureStatus,
    StructureType,
    User,
    UserRole,
)
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("v04-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("v04-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("v04-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


@pytest.fixture
async def v04_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        prod = User(
            cpf=PROD_CPF,
            full_name="Produtor Real Nome",
            phone="44999990000",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
        )
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin V04",
                    phone="44000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador V04",
                    phone="44000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                prod,
            ]
        )
        await db.flush()
        unit = ConsumerUnit(
            user_id=prod.id,
            uc_code="UC-ERP-1",
            property_name="Granja Real",
            region_feeder="ALIM-05",
        )
        db.add(unit)
        await db.flush()
        db.add(
            ProductionStructure(
                consumer_unit_id=unit.id,
                activity_type=ActivityType.AVICULTURA,
                structure_type=StructureType.ISOPAINEL,
                status=StructureStatus.VAZIO_SANITARIO,
                external_id="ERP-STRUCT-101",
            )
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


async def test_api_key_lifecycle_sync_and_anonymized_report(v04_client: AsyncClient):
    admin = await _login(v04_client, ADMIN_CPF)
    op = await _login(v04_client, OP_CPF)
    prod = await _login(v04_client, PROD_CPF)

    # Operator blocked from API key management
    assert (await v04_client.get("/api/v1/admin/api-keys", headers=op)).status_code == 403

    # Admin creates API key
    created = await v04_client.post(
        "/api/v1/admin/api-keys",
        headers=admin,
        json={"name": "ERP AgroCenter", "scopes": ["sync:structures"]},
    )
    assert created.status_code == 201
    key_id = created.json()["id"]
    key_v1 = created.json()["plaintext_key"]

    # Sync fails without key
    sync_payload = {
        "items": [
            {
                "external_id": "ERP-STRUCT-101",
                "status": "ATIVO",
                "housing_date": "2026-12-01",
                "animal_count": 30000,
            },
            {"external_id": "DOES-NOT-EXIST", "status": "ATIVO"},
        ]
    }
    assert (
        await v04_client.post("/api/v1/integrations/structures/sync", json=sync_payload)
    ).status_code == 401

    # Sync succeeds with valid key
    sync_ok = await v04_client.post(
        "/api/v1/integrations/structures/sync",
        headers={"X-API-Key": key_v1},
        json=sync_payload,
    )
    assert sync_ok.status_code == 200
    assert sync_ok.json()["updated"] == 1
    assert sync_ok.json()["not_found"] == ["DOES-NOT-EXIST"]

    # Rotate key invalidates old key
    rotated = await v04_client.post(f"/api/v1/admin/api-keys/{key_id}/rotate", headers=admin)
    assert rotated.status_code == 200
    key_v2 = rotated.json()["plaintext_key"]
    assert key_v2 != key_v1
    assert (
        await v04_client.post(
            "/api/v1/integrations/structures/sync",
            headers={"X-API-Key": key_v1},
            json=sync_payload,
        )
    ).status_code == 401

    # Revoke new key blocks access
    assert (
        await v04_client.delete(f"/api/v1/admin/api-keys/{key_id}", headers=admin)
    ).status_code == 204
    assert (
        await v04_client.post(
            "/api/v1/integrations/structures/sync",
            headers={"X-API-Key": key_v2},
            json=sync_payload,
        )
    ).status_code == 401

    # Producer reports outage, operator exports anonymized CSV
    units = await v04_client.get("/api/v1/units", headers=prod)
    unit_id = units.json()[0]["id"]
    await v04_client.post("/api/v1/outages", headers=prod, json={"consumer_unit_id": unit_id})

    csv_resp = await v04_client.get("/api/v1/reports/outages.csv?anonymize=true", headers=op)
    assert csv_resp.status_code == 200
    assert "Produtor Real Nome" not in csv_resp.text
    assert "44999990000" not in csv_resp.text
    assert "UC-ERP-1" not in csv_resp.text
    assert "00000000000" in csv_resp.text
