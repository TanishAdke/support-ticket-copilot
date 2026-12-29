"""FastAPI entrypoint for the Support-Ticket AI Copilot."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from copilot import __version__
from copilot.config import get_settings
from copilot.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    init_db(settings.resolved_database_path)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Support-Ticket AI Copilot",
        description=(
            "Draft-only RU/EN support copilot with MCP tool sandboxing, "
            "human-in-the-loop approvals, PII redaction, model routing, "
            "and stratified evaluations."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "version": __version__,
            "llm_mode": settings.llm_mode,
        }

    @app.get("/api/meta")
    def meta() -> dict[str, object]:
        return {
            "name": "support-ticket-copilot",
            "mode": "copilot-draft-only",
            "languages": ["en", "ru"],
            "max_tool_iterations": settings.max_tool_iterations,
            "milestone": "M0-foundation",
        }

    return app


app = create_app()
