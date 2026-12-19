from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import (
    ActivityType,
    GeneratorType,
    StructureStatus,
    StructureType,
    SystemSetting,
    User,
    UserRole,
)
from app.services.criticality_engine import calculate_structure_criticality
from app.services.settings_catalog import validate_setting_value
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("gov-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("gov-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("gov-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


def test_reference_scenarios_poultry_swine_aquaculture():
    ref = date(2026, 12, 19)

    # Avicultura: extremos > meio > vazio
    p_early = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=3),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    p_mid = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=15),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    p_late = calculate_structure_criticality(
        activity_type=ActivityType.AVICULTURA,
        structure_type=StructureType.ISOPAINEL,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=35),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    assert p_early.score > p_mid.score
    assert p_late.score > p_mid.score

    # Suinocultura: maternidade/terminacao > crescimento
    s_mat = calculate_structure_criticality(
        activity_type=ActivityType.SUINOCULTURA,
        structure_type=StructureType.FECHADO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=10),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    s_mid = calculate_structure_criticality(
        activity_type=ActivityType.SUINOCULTURA,
        structure_type=StructureType.FECHADO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=60),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    s_fin = calculate_structure_criticality(
        activity_type=ActivityType.SUINOCULTURA,
        structure_type=StructureType.FECHADO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=120),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    assert s_mat.score > s_mid.score
    assert s_fin.score > s_mid.score

    # Piscicultura: risco cresce com dias de cultivo
    a_early = calculate_structure_criticality(
        activity_type=ActivityType.PISCICULTURA,
        structure_type=StructureType.REVESTIDO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=20),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    a_late = calculate_structure_criticality(
        activity_type=ActivityType.PISCICULTURA,
        structure_type=StructureType.REVESTIDO,
        status=StructureStatus.ATIVO,
        housing_date=ref - timedelta(days=170),
        has_generator=GeneratorType.NONE,
        reference_date=ref,
    )
    assert a_late.score > a_early.score


def test_typed_settings_catalog_validation():
    assert validate_setting_value("critical_score_threshold", 75.0) is None
    assert validate_setting_value("critical_score_threshold", 150.0) is not None
    assert validate_setting_value("sla_critical_minutes", 2) is not None
    assert validate_setting_value("sla_critical_minutes", 30.5) is not None
    assert validate_setting_value("producer_restore_auto_resolve", "yes") is not None
    assert validate_setting_value("producer_restore_auto_resolve", True) is None


@pytest.fixture
async def gov_client():
    login_rate_limiter.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin Gov",
                    phone="00000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador Gov",
                    phone="00000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                User(
                    cpf=PROD_CPF,
                    full_name="Produtor Gov",
                    phone="00000000003",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.PRODUTOR,
                ),
                SystemSetting(
                    key="scoring_policy_version",
                    value_json="v2.1-poc",
                    description="Versao ativa",
                    is_sensitive=False,
                ),
                SystemSetting(
                    key="critical_score_threshold",
                    value_json=70.0,
                    description="Threshold",
                    is_sensitive=False,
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


async def test_breakdown_persistence_settings_bounds_and_simulation(gov_client: AsyncClient):
    admin = await _login(gov_client, ADMIN_CPF)
    op = await _login(gov_client, OP_CPF)
    prod = await _login(gov_client, PROD_CPF)

    # Create UC + structure
    u = await gov_client.post(
        "/api/v1/units",
        headers=prod,
        json={"uc_code": "UC-GOV-1", "property_name": "Granja Gov", "has_generator": "MANUAL"},
    )
    assert u.status_code == 201
    unit_id = u.json()["id"]
    await gov_client.post(
        "/api/v1/units/structures",
        headers=prod,
        json={
            "consumer_unit_id": unit_id,
            "activity_type": "AVICULTURA",
            "structure_type": "CORTINA",
            "status": "ATIVO",
            "housing_date": (date.today() - timedelta(days=30)).isoformat(),
        },
    )

    # Outage persists policy version + full calculation breakdown
    out = await gov_client.post("/api/v1/outages", headers=prod, json={"consumer_unit_id": unit_id})
    assert out.status_code == 201
    body = out.json()
    assert body["scoring_policy_version"] == "v2.1-poc"
    br = body["criticality_breakdown_json"]
    assert br["policy_version"] == "v2.1-poc"
    assert br["base_weight"] == 42.0
    assert br["generator_multiplier"] == 0.65
    assert br["outage_bonus"] == 18.0
    assert br["final_score"] == body["criticality_snapshot"]

    # Out-of-bounds setting rejected (422)
    bad = await gov_client.put(
        "/api/v1/admin/settings/critical_score_threshold",
        headers=admin,
        json={"value_json": 150.0},
    )
    assert bad.status_code == 422

    # Simulation RBAC (operator blocked, admin allowed)
    sim_payload = {"candidate_outage_bonus": 30.0, "candidate_policy_version": "v2.2-draft"}
    assert (
        await gov_client.post("/api/v1/admin/scoring/simulate", headers=op, json=sim_payload)
    ).status_code == 403
    sim = await gov_client.post("/api/v1/admin/scoring/simulate", headers=admin, json=sim_payload)
    assert sim.status_code == 200
    sim_body = sim.json()
    assert sim_body["current_policy_version"] == "v2.1-poc"
    assert sim_body["candidate_policy_version"] == "v2.2-draft"
    assert sim_body["total_units_evaluated"] == 1
    assert sim_body["scenarios"][0]["delta"] == 12.0
