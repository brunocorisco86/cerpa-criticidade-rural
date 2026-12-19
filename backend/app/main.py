import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin,
    auth,
    dashboard,
    geo,
    imports,
    integrations,
    mdm,
    metrics,
    outages,
    reports,
    units,
)
from app.core.config import get_settings
from app.core.telemetry import telemetry


def create_app() -> FastAPI:
    settings = get_settings()

    # Never expose OpenAPI / Swagger / ReDoc routes unless explicitly opted in.
    docs_url = "/docs" if settings.EXPOSE_API_DOCS else None
    redoc_url = "/redoc" if settings.EXPOSE_API_DOCS else None
    openapi_url = "/openapi.json" if settings.EXPOSE_API_DOCS else None

    app = FastAPI(
        title="CERPA Criticidade Rural API",
        version="0.1.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000.0
        telemetry.record_request(duration_ms)
        response.headers["X-Request-ID"] = request_id
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
        # Generic message so stack traces, SQL errors or env vars never leak.
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno ao processar a solicitação."},
        )

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(metrics.router)

    api_prefix = "/api/v1"
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(units.router, prefix=api_prefix)
    app.include_router(outages.router, prefix=api_prefix)
    app.include_router(dashboard.router, prefix=api_prefix)
    app.include_router(geo.router, prefix=api_prefix)
    app.include_router(reports.router, prefix=api_prefix)
    app.include_router(integrations.sync_router, prefix=api_prefix)
    app.include_router(integrations.keys_router, prefix=api_prefix)
    app.include_router(mdm.router, prefix=api_prefix)
    app.include_router(admin.router, prefix=api_prefix)
    app.include_router(imports.router, prefix=api_prefix)

    return app


app = create_app()
