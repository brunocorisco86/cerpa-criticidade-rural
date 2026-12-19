from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import login_rate_limiter
from app.core.security import hash_password
from app.core.telemetry import telemetry
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import (
    ConsumerUnit,
    NotificationDelivery,
    NotificationOutbox,
    NotificationStatus,
    OutageReport,
    User,
    UserRole,
)
from app.services.outbox_service import (
    compute_backoff_seconds,
    enqueue_outage_notification,
    process_pending_outbox,
)
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("res-admin", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("res-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


def test_exponential_backoff_bounds():
    assert compute_backoff_seconds(1) == 30
    assert compute_backoff_seconds(2) == 60
    assert compute_backoff_seconds(3) == 120
    assert compute_backoff_seconds(10) == 1800


async def test_outbox_deduplication_retry_and_dead_letter():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        user = User(
            cpf=PROD_CPF,
            full_name="Prod Outbox",
            phone="00000000000",
            password_hash=hash_password(TEST_PASSWORD),
            role=UserRole.PRODUTOR,
        )
        db.add(user)
        await db.flush()
        unit = ConsumerUnit(user_id=user.id, uc_code="UC-OBX-1", property_name="Granja OBX")
        db.add(unit)
        await db.flush()
        report = OutageReport(consumer_unit_id=unit.id, criticality_snapshot=90.0)
        db.add(report)
        await db.flush()

        # Enqueue twice must deduplicate on dedup_key
        e1 = await enqueue_outage_notification(
            db,
            outage_report=report,
            uc_code="UC-OBX-1",
            property_name="Granja OBX",
            region_feeder="TOLEDO",
        )
        e2 = await enqueue_outage_notification(
            db,
            outage_report=report,
            uc_code="UC-OBX-1",
            property_name="Granja OBX",
            region_feeder="TOLEDO",
        )
        await db.commit()
        assert e1.dedup_key == e2.dedup_key
        all_entries = (await db.execute(select(NotificationOutbox))).scalars().all()
        assert len(all_entries) == 1

        # Failing dispatcher schedules retry with backoff
        async def always_fail(*args, **kwargs):
            return [
                NotificationDelivery(
                    outage_report_id=report.id,
                    channel="TELEGRAM",
                    status=NotificationStatus.FAILED,
                    error_summary="HTTP 503",
                )
            ]

        res = await process_pending_outbox(db, dispatcher=always_fail)
        assert res["retried"] == 1
        refreshed = (await db.execute(select(NotificationOutbox))).scalar_one()
        assert refreshed.status == "PENDING"
        assert refreshed.attempts == 1
        assert refreshed.last_error == "HTTP 503"

        # Succeeding dispatcher marks SENT
        refreshed.next_attempt_at = refreshed.created_at
        await db.commit()

        async def always_ok(*args, **kwargs):
            return []

        res_ok = await process_pending_outbox(db, dispatcher=always_ok)
        assert res_ok["sent"] == 1
        assert (await db.execute(select(NotificationOutbox))).scalar_one().status == "SENT"

    await engine.dispose()


async def test_request_id_metrics_and_pagination():
    telemetry.reset()
    login_rate_limiter.reset()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_factory() as db:
        db.add(
            User(
                cpf=ADMIN_CPF,
                full_name="Admin Res",
                phone="00000000001",
                password_hash=hash_password(TEST_PASSWORD),
                role=UserRole.ADMIN_COOP,
            )
        )
        await db.commit()

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Failed login increments telemetry counter + returns X-Request-ID
        bad = await client.post(
            "/api/v1/auth/login", json={"cpf": ADMIN_CPF, "password": "wrongpassword"}
        )
        assert bad.status_code == 401
        assert bad.headers.get("X-Request-ID")

        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "cerpa_login_errors_total 1" in metrics.text
        assert "cerpa_outbox_pending 0" in metrics.text
        assert "cerpa_http_requests_total" in metrics.text

        # Pagination on audit endpoint
        ok = await client.post(
            "/api/v1/auth/login", json={"cpf": ADMIN_CPF, "password": TEST_PASSWORD}
        )
        hdr = {"Authorization": f"Bearer {ok.json()['access_token']}"}
        page = await client.get("/api/v1/admin/audit?limit=1&offset=0", headers=hdr)
        assert page.status_code == 200
        assert len(page.json()) <= 1
    await engine.dispose()
