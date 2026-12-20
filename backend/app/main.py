"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.composition import register_hooks
from app.config import get_settings
from app.core.errors import ConflictError, DomainError, DomainValidationError, NotFoundError
from app.db import get_sessionmaker
from app.health import router as health_router
from app.logging_config import configure_logging, get_logger
from app.modules.dashboard.router import reports_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.discovery.router import router as discovery_router
from app.modules.discovery.router import search_router, sources_router
from app.modules.discovery.search import SearchService
from app.modules.intelligence.router import router as intelligence_router
from app.modules.matching.router import router as matching_router
from app.modules.profile.router import router as profile_router
from app.modules.tracker.router import router as tracker_router

_STATUS_BY_ERROR = {NotFoundError: 404, ConflictError: 409, DomainValidationError: 422}


async def _domain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    status_code = next((s for t, s in _STATUS_BY_ERROR.items() if isinstance(exc, t)), 400)
    extra = getattr(exc, "extra", {})
    return JSONResponse(status_code=status_code, content={"detail": str(exc), **extra})


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # A search that was running when the previous process died is marked "interrupted".
    try:
        with get_sessionmaker()() as session:
            recovered = SearchService(session).recover_interrupted()
        if recovered:
            get_logger(__name__).info("search_runs_recovered", count=recovered)
    except Exception as exc:  # noqa: BLE001 - startup must not depend on the database
        get_logger(__name__).warning("search_recovery_skipped", error_type=type(exc).__name__)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="Job Search Intelligence System API",
        version=__version__,
        description="Personal job discovery, explainable fit evaluation and application tracking.",
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(DomainError, _domain_error_handler)
    app.include_router(health_router)
    app.include_router(profile_router)
    app.include_router(discovery_router)
    app.include_router(search_router)
    app.include_router(sources_router)
    app.include_router(matching_router)
    app.include_router(tracker_router)
    app.include_router(dashboard_router)
    app.include_router(reports_router)
    app.include_router(intelligence_router)
    register_hooks()

    get_logger(__name__).info(
        "app_started", env=settings.app_env, llm_provider=settings.llm_provider
    )
    return app


app = create_app()
