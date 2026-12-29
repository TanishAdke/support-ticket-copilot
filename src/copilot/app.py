"""FastAPI entrypoint for the Support-Ticket AI Copilot."""

import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from copilot import __version__
from copilot.config import REPO_ROOT, get_settings
from copilot.db import get_connection
from copilot.guardrails.approval import ApprovalError, append_audit_log, issue_approval_token
from copilot.guardrails.pii import redact_pii
from copilot.interfaces import OperatorContext, OperatorRole
from copilot.kb import load_kb_documents
from copilot.mcp_server.handlers import get_order_tool, issue_refund_tool
from copilot.orchestrator import triage_ticket
from copilot.schemas import DraftResponse, DraftReviewInput, Language, TicketInput
from copilot.seed import seed_db


class IssueApprovalBody(BaseModel):
    action: str
    target_id: str
    reason: str
    operator_id: str = "operator-local"
    operator_role: OperatorRole = OperatorRole.OPERATOR
    tenant_id: str = "default"
    idempotency_key: str | None = None


class ExecuteRefundBody(BaseModel):
    order_id: str
    amount: float
    reason: str
    approval_token: str
    idempotency_key: str | None = None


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
            "milestone": "M6-deploy-ready",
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

    @app.post("/api/triage", response_model=DraftResponse)
    def triage_custom_ticket(ticket: TicketInput) -> DraftResponse:
        return triage_ticket(ticket, db_path=settings.resolved_database_path)

    @app.post("/api/triage/{ticket_id}", response_model=DraftResponse)
    def triage_saved_ticket(ticket_id: str) -> DraftResponse:
        seed_db(settings.resolved_database_path)
        with get_connection(settings.resolved_database_path) as conn:
            row = conn.execute(
                """
                SELECT ticket_id, customer_id, order_id, language, subject, body, created_at
                FROM tickets
                WHERE ticket_id = ?
                """,
                (ticket_id.strip().upper(),),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")

        ticket = TicketInput(
            ticket_id=row["ticket_id"],
            customer_id=row["customer_id"],
            order_id=row["order_id"],
            language=Language(row["language"]),
            subject=row["subject"],
            body=row["body"],
            created_at=datetime.fromisoformat(row["created_at"].replace("Z", "+00:00")),
        )
        return triage_ticket(ticket, db_path=settings.resolved_database_path)

    @app.post("/api/reviews")
    def submit_draft_review(review: DraftReviewInput) -> dict[str, object]:
        seed_db(settings.resolved_database_path)
        now_iso = datetime.now(UTC).isoformat()
        with get_connection(settings.resolved_database_path) as conn:
            ticket_exists = conn.execute(
                "SELECT 1 FROM tickets WHERE ticket_id = ?",
                (review.ticket_id,),
            ).fetchone()
            if ticket_exists is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Ticket '{review.ticket_id}' not found.",
                )
            cursor = conn.execute(
                """
                INSERT INTO draft_reviews
                    (ticket_id, draft_text, final_text, action, operator_id,
                     prompt_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review.ticket_id,
                    review.draft_text,
                    review.final_text,
                    review.action.value,
                    review.operator_id,
                    review.prompt_version,
                    now_iso,
                ),
            )
            append_audit_log(
                conn,
                ticket_id=review.ticket_id,
                actor=review.operator_id,
                event_type="draft_reviewed",
                payload={"action": review.action.value, "prompt_version": review.prompt_version},
            )
            conn.commit()
        return {
            "review_id": cursor.lastrowid,
            "ticket_id": review.ticket_id,
            "action": review.action.value,
            "created_at": now_iso,
        }

    @app.post("/api/approvals")
    def create_approval(body: IssueApprovalBody) -> dict[str, str]:
        context = OperatorContext(
            operator_id=body.operator_id,
            role=body.operator_role,
            tenant_id=body.tenant_id,
        )
        try:
            return issue_approval_token(
                action=body.action,
                target_id=body.target_id.strip().upper(),
                reason=body.reason,
                context=context,
                idempotency_key=body.idempotency_key,
                db_path=settings.resolved_database_path,
                secret=settings.approval_secret,
            )
        except ApprovalError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from exc

    @app.get("/api/audit-log")
    def get_audit_log(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> dict[str, object]:
        seed_db(settings.resolved_database_path)
        with get_connection(settings.resolved_database_path) as conn:
            rows = conn.execute(
                """
                SELECT id, ticket_id, actor, event_type, payload_json, created_at
                FROM audit_log
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return {"count": len(rows), "events": [dict(row) for row in rows]}

    @app.get("/api/eval-runs")
    def list_eval_runs(limit: Annotated[int, Query(ge=1, le=50)] = 20) -> dict[str, object]:
        seed_db(settings.resolved_database_path)
        with get_connection(settings.resolved_database_path) as conn:
            rows = conn.execute(
                """
                SELECT run_id, prompt_version, retriever_name, router_policy,
                       llm_mode, summary_json, created_at
                FROM eval_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return {"count": len(rows), "runs": [dict(row) for row in rows]}

    @app.get("/api/orders/{order_id}")
    def get_order(order_id: str) -> dict[str, object]:
        seed_db(settings.resolved_database_path)
        return get_order_tool(order_id, db_path=settings.resolved_database_path)

    @app.post("/api/actions/issue-refund")
    def execute_refund(body: ExecuteRefundBody) -> dict[str, object]:
        try:
            return issue_refund_tool(
                order_id=body.order_id,
                amount=body.amount,
                reason=body.reason,
                approval_token=body.approval_token,
                idempotency_key=body.idempotency_key,
                db_path=settings.resolved_database_path,
                secret=settings.approval_secret,
            )
        except ApprovalError as exc:
            raise HTTPException(
                status_code=exc.status_code,
                detail={"code": exc.code, "message": exc.message},
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"message": str(exc)}) from exc

    @app.get("/api/eval-report")
    def get_eval_report() -> dict[str, object]:
        eval_dir = REPO_ROOT / "data" / "eval"
        latest_path = eval_dir / "latest_report.json"
        baseline_path = eval_dir / "baseline_report.json"
        latest = (
            json.loads(latest_path.read_text(encoding="utf-8"))
            if latest_path.is_file()
            else None
        )
        baseline = (
            json.loads(baseline_path.read_text(encoding="utf-8"))
            if baseline_path.is_file()
            else None
        )
        return {"baseline": baseline, "latest": latest}

    # Serve built Operator Copilot UI (web/dist) when present for single-container deploys.
    web_dist = REPO_ROOT / "web" / "dist"
    assets_dir = web_dist / "assets"
    index_html = web_dist / "index.html"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="web-assets")
    if index_html.is_file():
        @app.get("/", include_in_schema=False)
        def serve_ui_root() -> FileResponse:
            return FileResponse(index_html)

    return app


app = create_app()
