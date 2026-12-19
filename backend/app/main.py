"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.config import get_settings
from app.health import router as health_router
from app.logging_config import configure_logging, get_logger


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
    app.include_router(health_router)
    # Business routers are mounted under /api/v1 as modules are implemented.

    get_logger(__name__).info(
        "app_started", env=settings.app_env, llm_provider=settings.llm_provider
    )
    return app


app = create_app()
