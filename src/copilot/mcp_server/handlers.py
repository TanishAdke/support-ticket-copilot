"""Plain Python tool & resource handlers shared by the MCP server and FastAPI.

Keeping business logic out of the MCP transport layer makes every handler easy to
unit-test, call in-process from FastAPI, and expose over MCP stdio unchanged.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from copilot import __version__
from copilot.config import get_settings
from copilot.db import get_connection, init_db
from copilot.guardrails.approval import (
    ApprovalError,
    append_audit_log,
    verify_and_consume_token,
)
from copilot.interfaces import Retriever
from copilot.kb import load_kb_documents
from copilot.retrieval import KeywordBM25Retriever
from copilot.schemas import Language, TicketInput

ALLOWED_ACCOUNT_STATUSES = frozenset({"active", "restricted", "suspended"})


def _resolved_db(db_path: Path | None) -> Path:
    path = db_path or get_settings().resolved_database_path
    init_db(path)
    return path


# ---------------------------------------------------------------------------
# Read-only MCP Resources (passive nouns)
# ---------------------------------------------------------------------------


def get_kb_policies_resource(kb_root: Path | None = None) -> dict[str, Any]:
    docs = load_kb_documents(kb_root=kb_root)
    return {
        "count": len(docs),
        "documents": [
            {"doc_id": doc.doc_id, "language": doc.language.value, "title": doc.title}
            for doc in docs
        ],
    }


def get_ticket_schema_resource() -> dict[str, Any]:
    return TicketInput.model_json_schema()


def get_system_health_resource(db_path: Path | None = None) -> dict[str, Any]:
    path = _resolved_db(db_path)
    with get_connection(path) as conn:
        ticket_count = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    return {
        "status": "ok",
        "version": __version__,
        "llm_mode": get_settings().llm_mode,
        "tickets": ticket_count,
        "orders": order_count,
    }


# ---------------------------------------------------------------------------
# Safe Read Tools (side-effect free)
# ---------------------------------------------------------------------------


def search_kb_tool(
    query: str,
    language: str = "en",
    top_k: int = 3,
    *,
    retriever: Retriever | None = None,
) -> dict[str, Any]:
    lang = Language(language.lower())
    active_retriever = retriever or KeywordBM25Retriever()
    citations = active_retriever.search(query, lang, top_k=max(1, min(top_k, 10)))
    return {
        "retriever": active_retriever.name,
        "language": lang.value,
        "count": len(citations),
        "citations": [c.model_dump() for c in citations],
    }


def get_order_tool(order_id: str, *, db_path: Path | None = None) -> dict[str, Any]:
    path = _resolved_db(db_path)
    with get_connection(path) as conn:
        row = conn.execute(
            """
            SELECT order_id, customer_id, status, total_amount, currency, eta_window, updated_at
            FROM orders
            WHERE order_id = ?
            """,
            (order_id.strip().upper(),),
        ).fetchone()
    if row is None:
        return {"found": False, "error": f"Order '{order_id}' not found."}
    return {"found": True, "order": dict(row)}


def get_ticket_history_tool(customer_id: str, *, db_path: Path | None = None) -> dict[str, Any]:
    path = _resolved_db(db_path)
    with get_connection(path) as conn:
        rows = conn.execute(
            """
            SELECT ticket_id, order_id, language, subject, status, created_at
            FROM tickets
            WHERE customer_id = ?
            ORDER BY created_at DESC
            """,
            (customer_id.strip().upper(),),
        ).fetchall()
    return {
        "customer_id": customer_id.strip().upper(),
        "count": len(rows),
        "tickets": [dict(row) for row in rows],
    }


# ---------------------------------------------------------------------------
# Destructive Tools (require single-use signed server-side approval token)
# ---------------------------------------------------------------------------


def issue_refund_tool(
    order_id: str,
    amount: float,
    reason: str,
    approval_token: str,
    idempotency_key: str | None = None,
    *,
    db_path: Path | None = None,
    secret: str | None = None,
) -> dict[str, Any]:
    normalized_order = order_id.strip().upper()
    path = _resolved_db(db_path)

    with get_connection(path) as conn:
        if idempotency_key:
            cached = conn.execute(
                "SELECT result_json FROM mutating_actions WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if cached is not None:
                replay = json.loads(cached["result_json"])
                replay["idempotent_replay"] = True
                return replay

        try:
            approval = verify_and_consume_token(
                conn,
                approval_token=approval_token,
                expected_action="issue_refund",
                expected_target_id=normalized_order,
                secret=secret,
            )
        except ApprovalError as exc:
            append_audit_log(
                conn,
                ticket_id=None,
                actor="mcp-server",
                event_type="destructive_action_denied",
                payload={
                    "action": "issue_refund",
                    "target_id": normalized_order,
                    "error_code": exc.code,
                },
            )
            conn.commit()
            raise

        order = conn.execute(
            "SELECT order_id, total_amount, currency, status FROM orders WHERE order_id = ?",
            (normalized_order,),
        ).fetchone()
        if order is None:
            conn.rollback()
            raise ValueError(f"Order '{normalized_order}' does not exist.")
        if amount <= 0 or amount > float(order["total_amount"]):
            conn.rollback()
            raise ValueError(
                f"Refund amount {amount} must be between 0 and {order['total_amount']}."
            )

        now_iso = datetime.now(UTC).isoformat()
        conn.execute(
            "UPDATE orders SET status = 'refund_requested', updated_at = ? WHERE order_id = ?",
            (now_iso, normalized_order),
        )
        result = {
            "status": "refund_requested",
            "order_id": normalized_order,
            "amount": round(float(amount), 2),
            "currency": order["currency"],
            "reason": reason,
            "approved_by": approval["operator_id"],
            "token_id": approval["token_id"],
            "idempotent_replay": False,
        }

        effective_key = idempotency_key or approval["idempotency_key"] or approval["token_id"]
        conn.execute(
            """
            INSERT INTO mutating_actions
                (idempotency_key, action, target_id, token_id, operator_id,
                 result_json, executed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                effective_key,
                "issue_refund",
                normalized_order,
                approval["token_id"],
                approval["operator_id"],
                json.dumps(result, ensure_ascii=False),
                now_iso,
            ),
        )
        append_audit_log(
            conn,
            ticket_id=None,
            actor=approval["operator_id"],
            event_type="issue_refund_executed",
            payload=result,
        )
        conn.commit()
        return result


def update_account_status_tool(
    customer_id: str,
    status: str,
    reason: str,
    approval_token: str,
    idempotency_key: str | None = None,
    *,
    db_path: Path | None = None,
    secret: str | None = None,
) -> dict[str, Any]:
    normalized_customer = customer_id.strip().upper()
    normalized_status = status.strip().lower()
    if normalized_status not in ALLOWED_ACCOUNT_STATUSES:
        raise ValueError(
            f"Invalid account status '{status}'. Allowed: {sorted(ALLOWED_ACCOUNT_STATUSES)}."
        )

    path = _resolved_db(db_path)
    with get_connection(path) as conn:
        if idempotency_key:
            cached = conn.execute(
                "SELECT result_json FROM mutating_actions WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if cached is not None:
                replay = json.loads(cached["result_json"])
                replay["idempotent_replay"] = True
                return replay

        try:
            approval = verify_and_consume_token(
                conn,
                approval_token=approval_token,
                expected_action="update_account_status",
                expected_target_id=normalized_customer,
                secret=secret,
            )
        except ApprovalError as exc:
            append_audit_log(
                conn,
                ticket_id=None,
                actor="mcp-server",
                event_type="destructive_action_denied",
                payload={
                    "action": "update_account_status",
                    "target_id": normalized_customer,
                    "error_code": exc.code,
                },
            )
            conn.commit()
            raise

        customer = conn.execute(
            "SELECT customer_id, tier FROM customers WHERE customer_id = ?",
            (normalized_customer,),
        ).fetchone()
        if customer is None:
            conn.rollback()
            raise ValueError(f"Customer '{normalized_customer}' does not exist.")

        now_iso = datetime.now(UTC).isoformat()
        conn.execute(
            "UPDATE customers SET account_status = ? WHERE customer_id = ?",
            (normalized_status, normalized_customer),
        )
        result = {
            "status": "updated",
            "customer_id": normalized_customer,
            "new_account_status": normalized_status,
            "reason": reason,
            "approved_by": approval["operator_id"],
            "token_id": approval["token_id"],
            "idempotent_replay": False,
        }

        effective_key = idempotency_key or approval["idempotency_key"] or approval["token_id"]
        conn.execute(
            """
            INSERT INTO mutating_actions
                (idempotency_key, action, target_id, token_id, operator_id,
                 result_json, executed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                effective_key,
                "update_account_status",
                normalized_customer,
                approval["token_id"],
                approval["operator_id"],
                json.dumps(result, ensure_ascii=False),
                now_iso,
            ),
        )
        append_audit_log(
            conn,
            ticket_id=None,
            actor=approval["operator_id"],
            event_type="update_account_status_executed",
            payload=result,
        )
        conn.commit()
        return result
