"""FastAPI entrypoint for the Support-Ticket AI Copilot."""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from copilot import __version__
from copilot.config import get_settings
from copilot.db import get_connection
from copilot.guardrails.pii import redact_pii
from copilot.kb import load_kb_documents
from copilot.schemas import Language
from copilot.seed import seed_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    seed_db(settings.resolved_database_path)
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
            "milestone": "M1-seed-and-pii",
        }

    @app.get("/api/kb")
    def list_kb(language: Annotated[Language | None, Query()] = None) -> dict[str, object]:
        docs = load_kb_documents(language=language)
        return {
            "count": len(docs),
            "documents": [
                {"doc_id": doc.doc_id, "language": doc.language.value, "title": doc.title}
                for doc in docs
            ],
        }

    @app.get("/api/tickets")
    def list_tickets(language: Annotated[Language | None, Query()] = None) -> dict[str, object]:
        seed_db(settings.resolved_database_path)
        sql = (
            "SELECT ticket_id, customer_id, order_id, language, subject, body, status, created_at "
            "FROM tickets"
        )
        params: tuple[object, ...] = ()
        if language is not None:
            sql += " WHERE language = ?"
            params = (language.value,)
        sql += " ORDER BY ticket_id ASC"

        with get_connection(settings.resolved_database_path) as conn:
            rows = conn.execute(sql, params).fetchall()

        items = []
        for row in rows:
            redacted = redact_pii(row["body"])
            items.append(
                {
                    "ticket_id": row["ticket_id"],
                    "customer_id": row["customer_id"],
                    "order_id": row["order_id"],
                    "language": row["language"],
                    "subject": row["subject"],
                    "body_masked": redacted.masked_text,
                    "pii_entities_redacted": redacted.entities_found,
                    "status": row["status"],
                    "created_at": row["created_at"],
                }
            )
        return {"count": len(items), "tickets": items}

    return app


app = create_app()
