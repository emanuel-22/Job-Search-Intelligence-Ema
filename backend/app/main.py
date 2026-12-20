"""FastAPI application factory."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import get_settings
from app.core.errors import ConflictError, DomainError, DomainValidationError, NotFoundError
from app.health import router as health_router
from app.logging_config import configure_logging, get_logger
from app.modules.discovery.router import router as discovery_router
from app.modules.profile.router import router as profile_router

_STATUS_BY_ERROR = {NotFoundError: 404, ConflictError: 409, DomainValidationError: 422}


async def _domain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    status_code = next((s for t, s in _STATUS_BY_ERROR.items() if isinstance(exc, t)), 400)
    return JSONResponse(status_code=status_code, content={"detail": str(exc)})


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="Job Search Intelligence System API",
        version=__version__,
        description="Personal job discovery, explainable fit evaluation and application tracking.",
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

    get_logger(__name__).info(
        "app_started", env=settings.app_env, llm_provider=settings.llm_provider
    )
    return app


app = create_app()
