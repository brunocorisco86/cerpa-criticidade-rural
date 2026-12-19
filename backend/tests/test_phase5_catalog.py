import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import (
    ActivityType,
    ConsumerUnit,
    ExternalIdentifier,
    ProductionDomain,
    ProductionStructure,
    StructureStatus,
    StructureType,
    StructureTypeCatalog,
    User,
    UserRole,
)
from app.services.catalog_adapter import LEGACY_TO_CATALOG
from app.services.criticality_engine import DEFAULT_BASE_WEIGHTS
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("p5-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("p5-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("p5-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


def test_every_legacy_weight_has_catalog_mapping():
    for pair in DEFAULT_BASE_WEIGHTS:
        assert pair in LEGACY_TO_CATALOG, f"Missing catalog mapping for {pair}"


@pytest.fixture
async def p5_env():
    login_rate_limiter.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        domain = ProductionDomain(code="POULTRY", name="Avicultura", default_load_unit="BIRDS")
        db.add(domain)
        await db.flush()
        db.add_all(
            [
                StructureTypeCatalog(
                    domain_id=domain.id, code="ISOTERMICO", name="Isotermico", base_weight=78.0
                ),
                StructureTypeCatalog(
                    domain_id=domain.id, code="CLIMATIZADO", name="Climatizado", base_weight=74.0
                ),
                StructureTypeCatalog(
                    domain_id=domain.id, code="CONVENCIONAL", name="Convencional", base_weight=42.0
                ),
            ]
        )
        prod = User(
            cpf=PROD_CPF,
            full_name="Produtor P5",
            phone="00000000000",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
        )
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin P5",
                    phone="00000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador P5",
                    phone="00000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                prod,
            ]
        )
        await db.flush()
        unit = ConsumerUnit(user_id=prod.id, uc_code="UC-P5-1", property_name="Granja P5")
        db.add(unit)
        await db.flush()
        db.add(
            ProductionStructure(
                consumer_unit_id=unit.id,
                activity_type=ActivityType.AVICULTURA,
                structure_type=StructureType.ISOPAINEL,
                status=StructureStatus.VAZIO_SANITARIO,
                external_id="MT-AVI-501",
            )
        )
        await db.commit()

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory
    await engine.dispose()


async def _login(client: AsyncClient, cpf: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"cpf": cpf, "password": TEST_PASSWORD})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def test_sync_v2_reconciliation_and_catalog_equivalence(p5_env):
    client, session_factory = p5_env
    admin = await _login(client, ADMIN_CPF)
    op = await _login(client, OP_CPF)

    # Equivalence endpoint RBAC & exact match
    assert (await client.get("/api/v1/admin/catalog/equivalence", headers=op)).status_code == 403
    eq = await client.get("/api/v1/admin/catalog/equivalence", headers=admin)
    assert eq.status_code == 200
    assert eq.json()["total_checked"] == 1
    assert eq.json()["equivalent"] is True
    assert eq.json()["mismatches_count"] == 0

    # Create API key
    created = await client.post(
        "/api/v1/admin/api-keys",
        headers=admin,
        json={"name": "MTech Sync", "scopes": ["sync:structures"]},
    )
    key = created.json()["plaintext_key"]

    # Invalid source_system rejected
    bad_src = await client.post(
        "/api/v1/integrations/v2/structures/sync",
        headers={"X-API-Key": key},
        json={
            "contract_version": "2.0",
            "source_system": "UNKNOWN_ERP",
            "items": [{"external_id": "MT-AVI-501", "status": "ATIVO"}],
        },
    )
    assert bad_src.status_code == 400

    payload = {
        "contract_version": "2.0",
        "source_system": "MTECH",
        "items": [
            {"external_id": "MT-AVI-501", "status": "ATIVO", "animal_count": 32000},
            {"external_id": "MT-MISSING", "status": "ATIVO"},
        ],
    }
    first = await client.post(
        "/api/v1/integrations/v2/structures/sync",
        headers={"X-API-Key": key},
        json=payload,
    )
    assert first.status_code == 200
    assert first.json()["updated"] == 1
    assert first.json()["unchanged"] == 0
    assert first.json()["not_found"] == ["MT-MISSING"]

    # Repeating identical payload reports unchanged=1 (idempotent reconciliation)
    second = await client.post(
        "/api/v1/integrations/v2/structures/sync",
        headers={"X-API-Key": key},
        json=payload,
    )
    assert second.status_code == 200
    assert second.json()["updated"] == 0
    assert second.json()["unchanged"] == 1

    # external_identifiers cross-reference persisted
    async with session_factory() as db:
        refs = (await db.execute(select(ExternalIdentifier))).scalars().all()
        assert len(refs) == 1
        assert refs[0].source_system == "MTECH"
        assert refs[0].external_key == "MT-AVI-501"
