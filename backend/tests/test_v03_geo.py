from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import SystemSetting, User, UserRole
from app.services.outage_clustering import (
    ActiveOutagePoint,
    detect_outage_clusters,
    haversine_km,
)
from scripts.anonymize_coop import synthetic_valid_cpf

ADMIN_CPF = synthetic_valid_cpf("v03-admin", "pytest-salt")
OP_CPF = synthetic_valid_cpf("v03-op", "pytest-salt")
PROD_CPF = synthetic_valid_cpf("v03-prod", "pytest-salt")
TEST_PASSWORD = "TestPassword#2026"


def test_haversine_distance_sanity():
    assert haversine_km(-24.28, -53.84, -24.28, -53.84) == 0.0
    dist = haversine_km(-24.281, -53.841, -24.290, -53.841)
    assert 0.9 < dist < 1.1


def test_feeder_and_spatial_clustering():
    now = datetime.now(UTC)
    points = [
        ActiveOutagePoint(1, 1, "UC-1", "P1", "ALIM-01", -24.280, -53.840, 88.0, 25000, now),
        ActiveOutagePoint(
            2, 2, "UC-2", "P2", "ALIM-01", -24.285, -53.845, 72.0, 18000, now + timedelta(minutes=5)
        ),
        ActiveOutagePoint(
            3, 3, "UC-3", "P3", "ALIM-01", -24.290, -53.849, 65.0, 10000, now + timedelta(minutes=9)
        ),
        # Separate geographic cluster without shared feeder
        ActiveOutagePoint(4, 4, "UC-4", "P4", None, -24.500, -53.500, 90.0, 5000, now),
        ActiveOutagePoint(
            5, 5, "UC-5", "P5", None, -24.505, -53.503, 55.0, 5000, now + timedelta(minutes=3)
        ),
        ActiveOutagePoint(
            6, 6, "UC-6", "P6", None, -24.509, -53.506, 60.0, 5000, now + timedelta(minutes=6)
        ),
    ]
    clusters = detect_outage_clusters(points, min_outages=3, radius_km=3.0, window_minutes=60)
    assert len(clusters) == 2
    assert clusters[0].outage_count == 3
    reasons = {c.reason for c in clusters}
    assert "Provável abertura de religador/alimentador" in reasons


@pytest.fixture
async def v03_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as db:
        db.add_all(
            [
                User(
                    cpf=ADMIN_CPF,
                    full_name="Admin V03",
                    phone="44000000001",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.ADMIN_COOP,
                ),
                User(
                    cpf=OP_CPF,
                    full_name="Operador V03",
                    phone="44000000002",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.OPERADOR_CERPA,
                ),
                User(
                    cpf=PROD_CPF,
                    full_name="Produtor V03",
                    phone="44000000003",
                    password_hash=hash_password(TEST_PASSWORD),
                    role=UserRole.PRODUTOR,
                ),
                SystemSetting(
                    key="cluster_min_outages",
                    value_json=2,
                    description="Min",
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


async def test_geo_clusters_and_assets_rbac(v03_client: AsyncClient):
    admin = await _login(v03_client, ADMIN_CPF)
    op = await _login(v03_client, OP_CPF)
    prod = await _login(v03_client, PROD_CPF)

    # Producer blocked from geo endpoints
    assert (await v03_client.get("/api/v1/geo/clusters", headers=prod)).status_code == 403
    # Operator cannot create electrical assets
    op_create = await v03_client.post(
        "/api/v1/geo/assets",
        headers=op,
        json={"asset_type": "FEEDER", "code": "ALIM-X", "name": "Alimentador X"},
    )
    assert op_create.status_code == 403

    # Admin creates electrical asset
    adm_create = await v03_client.post(
        "/api/v1/geo/assets",
        headers=admin,
        json={
            "asset_type": "FEEDER",
            "code": "ALIM-01",
            "name": "Alimentador Norte",
            "latitude": -24.281,
            "longitude": -53.841,
        },
    )
    assert adm_create.status_code == 201

    # Two outages on same feeder trigger cluster (min_outages=2 in fixture)
    for code, lat in (("UC-G1", -24.281), ("UC-G2", -24.284)):
        u = await v03_client.post(
            "/api/v1/units",
            headers=prod,
            json={
                "uc_code": code,
                "property_name": f"Prop {code}",
                "region_feeder": "ALIM-01",
                "latitude": lat,
                "longitude": -53.841,
            },
        )
        assert u.status_code == 201
        await v03_client.post(
            "/api/v1/outages",
            headers=prod,
            json={"consumer_unit_id": u.json()["id"]},
        )

    clusters_resp = await v03_client.get("/api/v1/geo/clusters", headers=op)
    assert clusters_resp.status_code == 200
    body = clusters_resp.json()
    assert len(body["clusters"]) == 1
    assert body["clusters"][0]["outage_count"] == 2
    assert body["clusters"][0]["nearest_asset_code"] == "ALIM-01"
    assert body["clusters"][0]["nearest_asset_distance_km"] is not None
    assert len(body["assets"]) == 1
    assert len(body["points"]) == 2
