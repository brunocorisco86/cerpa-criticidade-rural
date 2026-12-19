from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import (
    ActivityType,
    CriticalityWeight,
    StructureType,
    SystemSetting,
    User,
    UserRole,
)
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("test-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("test-operator", "pytest-salt")
PROD1_CPF = synthetic_valid_cpf("test-prod-1", "pytest-salt")
PROD2_CPF = synthetic_valid_cpf("test-prod-2", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


@pytest.fixture
async def test_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin Teste",
                    phone="44000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador Teste",
                    phone="44000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                User(
                    cpf=PROD1_CPF,
                    full_name="Produtor Um",
                    phone="44000000003",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.PRODUTOR,
                ),
                User(
                    cpf=PROD2_CPF,
                    full_name="Produtor Dois",
                    phone="44000000004",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.PRODUTOR,
                ),
                CriticalityWeight(
                    activity_type=ActivityType.AVICULTURA,
                    structure_type=StructureType.ISOPAINEL,
                    base_weight=78.0,
                    age_rules_json={},
                ),
                SystemSetting(
                    key="critical_score_threshold",
                    value_json=70.0,
                    description="Limiar crítico",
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
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_api_docs_not_exposed_by_default(test_client: AsyncClient):
    for hidden_path in ("/docs", "/redoc", "/openapi.json"):
        resp = await test_client.get(hidden_path)
        assert resp.status_code == 404


async def test_end_to_end_rbac_and_outage_flow(test_client: AsyncClient):
    prod1_headers = await _login(test_client, PROD1_CPF)
    prod2_headers = await _login(test_client, PROD2_CPF)
    op_headers = await _login(test_client, OP_CPF)
    admin_headers = await _login(test_client, ADMIN_CPF)

    # 1. Producer creates UC and structure
    unit_resp = await test_client.post(
        "/api/v1/units",
        headers=prod1_headers,
        json={
            "uc_code": "UC-1001",
            "property_name": "Sítio Esperança",
            "region_feeder": "ALIM-01",
            "latitude": -24.281,
            "longitude": -53.841,
            "has_generator": "NONE",
        },
    )
    assert unit_resp.status_code == 201
    unit_id = unit_resp.json()["id"]

    struct_resp = await test_client.post(
        "/api/v1/units/structures",
        headers=prod1_headers,
        json={
            "consumer_unit_id": unit_id,
            "label": "Aviário 1",
            "activity_type": "AVICULTURA",
            "structure_type": "ISOPAINEL",
            "status": "ATIVO",
            "housing_date": (date.today() - timedelta(days=32)).isoformat(),
            "animal_count": 32000,
        },
    )
    assert struct_resp.status_code == 201
    assert struct_resp.json()["criticality_score"] > 80.0

    # 2. Producer 2 cannot report outage or edit Producer 1's UC
    forbidden_edit = await test_client.patch(
        f"/api/v1/units/{unit_id}",
        headers=prod2_headers,
        json={"property_name": "Invadido"},
    )
    assert forbidden_edit.status_code == 403

    forbidden_outage = await test_client.post(
        "/api/v1/outages",
        headers=prod2_headers,
        json={"consumer_unit_id": unit_id},
    )
    assert forbidden_outage.status_code == 403

    # 3. Producer 1 reports power outage
    outage_resp = await test_client.post(
        "/api/v1/outages",
        headers=prod1_headers,
        json={"consumer_unit_id": unit_id, "severity_note": "Fase caiu"},
    )
    assert outage_resp.status_code == 201
    outage_id = outage_resp.json()["id"]
    assert outage_resp.json()["status"] == "OPEN"

    # 4. Producers cannot access CERPA ranking or admin settings
    rank_resp = await test_client.get("/api/v1/dashboard/ranking", headers=prod1_headers)
    assert rank_resp.status_code == 403
    adm_prod = await test_client.get("/api/v1/admin/settings", headers=prod1_headers)
    assert adm_prod.status_code == 403
    adm_op = await test_client.get("/api/v1/admin/settings", headers=op_headers)
    assert adm_op.status_code == 403

    # 5. Operator views ranking and dispatches outage
    ranking = await test_client.get("/api/v1/dashboard/ranking", headers=op_headers)
    assert ranking.status_code == 200
    body = ranking.json()
    assert body["active_outages"] == 1
    assert body["items"][0]["uc_code"] == "UC-1001"
    assert body["items"][0]["has_active_outage"] is True

    dispatch = await test_client.patch(
        f"/api/v1/outages/{outage_id}/status",
        headers=op_headers,
        json={"status": "DISPATCHED"},
    )
    assert dispatch.status_code == 200
    assert dispatch.json()["status"] == "DISPATCHED"

    # 6. Admin updates closed settings and reads audit logs
    setting_resp = await test_client.put(
        "/api/v1/admin/settings/critical_score_threshold",
        headers=admin_headers,
        json={"value_json": 75.0},
    )
    assert setting_resp.status_code == 200
    assert setting_resp.json()["value_json"] == 75.0

    audit_resp = await test_client.get("/api/v1/admin/audit", headers=admin_headers)
    assert audit_resp.status_code == 200
    actions = [item["action"] for item in audit_resp.json()]
    assert "OUTAGE_REPORTED" in actions
    assert "SETTING_UPDATED" in actions
