import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.crypto import decrypt_secret, encrypt_secret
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
from app.services.notification_service import format_critical_outage_message
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("v02-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("v02-op", "pytest-salt")
PROD1_CPF = synthetic_valid_cpf("v02-prod1", "pytest-salt")
PROD2_CPF = synthetic_valid_cpf("v02-prod2", "pytest-salt")
ANON_IMPORT_CPF = synthetic_valid_cpf("csv-row-1", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


def test_secret_encryption_roundtrip_and_tamper():
    key = "super-master-key-for-tests-32bytes"
    token = encrypt_secret("123456:telegram-bot-secret", key)
    assert token.startswith("enc:v1:")
    assert "telegram-bot-secret" not in token
    assert decrypt_secret(token, key) == "123456:telegram-bot-secret"

    with pytest.raises(ValueError):
        decrypt_secret(token, "wrong-master-key")


def test_format_critical_outage_message():
    msg = format_critical_outage_message(
        uc_code="UC-777",
        property_name="Aviário Norte",
        region_feeder="ALIM-03",
        criticality_score=91.4,
        severity_note="Queda total",
    )
    assert "91 pts" in msg
    assert "UC-777" in msg
    assert "ALIM-03" in msg
    assert "Queda total" in msg


@pytest.fixture
async def v02_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin V02",
                    phone="44000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador V02",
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
                    key="producer_restore_auto_resolve",
                    value_json=True,
                    description="Auto resolve",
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


async def test_offline_idempotency_checkin_and_history(v02_client: AsyncClient):
    prod1 = await _login(v02_client, PROD1_CPF)
    prod2 = await _login(v02_client, PROD2_CPF)
    op = await _login(v02_client, OP_CPF)

    unit = await v02_client.post(
        "/api/v1/units",
        headers=prod1,
        json={
            "uc_code": "UC-V02-1",
            "property_name": "Granja Sol",
            "region_feeder": "ALIM-NORTE",
            "has_generator": "NONE",
        },
    )
    assert unit.status_code == 201
    unit_id = unit.json()["id"]

    # Same client_event_id twice returns same outage report
    first = await v02_client.post(
        "/api/v1/outages",
        headers=prod1,
        json={"consumer_unit_id": unit_id, "client_event_id": "evt-uuid-123"},
    )
    second = await v02_client.post(
        "/api/v1/outages",
        headers=prod1,
        json={"consumer_unit_id": unit_id, "client_event_id": "evt-uuid-123"},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    outage_id = first.json()["id"]

    # Producer 2 cannot restore Producer 1's outage
    blocked = await v02_client.post(
        f"/api/v1/outages/{outage_id}/producer-restore",
        headers=prod2,
        json={"note": "Indevido"},
    )
    assert blocked.status_code == 403

    # Producer 1 checks in "Energia voltou"
    restored = await v02_client.post(
        f"/api/v1/outages/{outage_id}/producer-restore",
        headers=prod1,
        json={"note": "Voltou normal"},
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "RESOLVED"
    assert restored.json()["producer_restored_at"] is not None
    assert restored.json()["duration_minutes"] is not None

    # History endpoint blocked for producer, available for operator
    assert (await v02_client.get("/api/v1/dashboard/history", headers=prod1)).status_code == 403
    hist = await v02_client.get("/api/v1/dashboard/history?days=30", headers=op)
    assert hist.status_code == 200
    body = hist.json()
    assert body["total_outages"] == 1
    assert body["resolved_outages"] == 1
    assert body["mttr_avg_minutes"] is not None
    assert body["top_feeders"][0]["region_feeder"] == "ALIM-NORTE"


async def test_csv_import_rbac_and_pii_guard(v02_client: AsyncClient):
    op = await _login(v02_client, OP_CPF)
    admin = await _login(v02_client, ADMIN_CPF)

    pii_csv = (
        "uc_code,cpf,email,activity_type,structure_type\n"
        f"UC-PII-1,{ANON_IMPORT_CPF},real@example.com,AVICULTURA,ISOPAINEL\n"
    )
    # Operator blocked
    op_prev = await v02_client.post(
        "/api/v1/admin/imports/preview",
        headers={**op, "Content-Type": "text/plain"},
        content=pii_csv,
    )
    assert op_prev.status_code == 403

    # Admin preview flags PII columns
    prev_pii = await v02_client.post(
        "/api/v1/admin/imports/preview",
        headers={**admin, "Content-Type": "text/plain"},
        content=pii_csv,
    )
    assert prev_pii.status_code == 200
    assert "email" in prev_pii.json()["pii_columns_detected"]
    assert "cpf" in prev_pii.json()["pii_columns_detected"]

    # Commit blocks un-anonymized PII
    commit_pii = await v02_client.post(
        "/api/v1/admin/imports/commit",
        headers={**admin, "Content-Type": "text/plain"},
        content=pii_csv,
    )
    assert commit_pii.status_code == 400

    # Valid anonymized CSV imports cleanly
    anon_csv = (
        "uc_code,cpf_anon,external_id,property_name,region_feeder,"
        "activity_type,structure_type,status,housing_date,has_generator\n"
        f"UC-ANON-9,{ANON_IMPORT_CPF},ANON-001,Propriedade Anon,ALIM-02,"
        "AVICULTURA,ISOPAINEL,ATIVO,2026-11-20,MANUAL\n"
    )
    prev_ok = await v02_client.post(
        "/api/v1/admin/imports/preview",
        headers={**admin, "Content-Type": "text/plain"},
        content=anon_csv,
    )
    assert prev_ok.status_code == 200
    assert prev_ok.json()["valid_rows"] == 1
    assert prev_ok.json()["pii_columns_detected"] == []

    commit_ok = await v02_client.post(
        "/api/v1/admin/imports/commit",
        headers={**admin, "Content-Type": "text/plain"},
        content=anon_csv,
    )
    assert commit_ok.status_code == 200
    assert commit_ok.json()["users_created"] == 1
    assert commit_ok.json()["units_upserted"] == 1
    assert commit_ok.json()["structures_upserted"] == 1
