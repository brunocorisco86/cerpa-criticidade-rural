import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


def test_sliding_window_rate_limiter_blocks_after_max():
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    limiter.check("k1")
    limiter.check("k1")
    limiter.check("k1")
    with pytest.raises(HTTPException) as exc:
        limiter.check("k1")
    assert exc.value.status_code == 429
    limiter.reset()
    limiter.check("k1")


async def test_metrics_endpoint_exposes_prometheus_gauges():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    app = create_app()

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/metrics")
        assert resp.status_code == 200
        assert "cerpa_active_outages 0" in resp.text
        assert "cerpa_consumer_units_total 0" in resp.text
        assert "cerpa_process_max_rss_bytes" in resp.text
    await engine.dispose()
