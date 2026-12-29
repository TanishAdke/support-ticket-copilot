"""End-to-end tests for M3: router, LLM clients, orchestrator, circuit breaker, and API."""

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from copilot.app import create_app
from copilot.config import get_settings
from copilot.db import get_connection
from copilot.interfaces import LLMClient
from copilot.llm import LocalDeterministicLLMClient
from copilot.mcp_server.handlers import get_order_tool
from copilot.orchestrator import iter_triage_events, triage_ticket
from copilot.schemas import Language, ModelTier, RiskLevel, TicketCategory, TicketInput
from copilot.seed import seed_db


def _load_seeded_ticket(db_path: Path, ticket_id: str) -> TicketInput:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
    assert row is not None
    return TicketInput(
        ticket_id=row["ticket_id"],
        customer_id=row["customer_id"],
        order_id=row["order_id"],
        language=Language(row["language"]),
        subject=row["subject"],
        body=row["body"],
        created_at=datetime.fromisoformat(row["created_at"].replace("Z", "+00:00")),
    )


def test_local_llm_client_satisfies_protocol() -> None:
    client = LocalDeterministicLLMClient()
    assert isinstance(client, LLMClient)


def test_orchestrator_end_to_end_across_all_12_seeded_tickets(tmp_path: Path) -> None:
    db_file = tmp_path / "m3.db"
    seed_db(db_file)

    # FAQ (EN + RU) -> FAST tier, grounded citation, not escalated
    for tid, expected_doc in (("T-001", "en:account_access"), ("T-002", "ru:account_access")):
        draft = triage_ticket(_load_seeded_ticket(db_file, tid), db_path=db_file)
        assert draft.route.category is TicketCategory.FAQ
        assert draft.route.model_tier is ModelTier.FAST
        assert draft.escalate_to_human is False
        assert draft.citations and draft.citations[0].doc_id == expected_doc

    # Order lookup (EN + RU) -> FAST tier, calls get_order, includes exact status
    for tid, expected_status in (("T-003", "in_transit"), ("T-004", "in_transit")):
        draft = triage_ticket(_load_seeded_ticket(db_file, tid), db_path=db_file)
        assert draft.route.category is TicketCategory.ORDER_LOOKUP
        assert draft.route.model_tier is ModelTier.FAST
        assert expected_status in draft.draft_reply
        assert any(e.tool_name == "get_order" and e.status == "ok" for e in draft.tool_trace)

    # Billing / refund (EN + RU) -> REASONING, escalated, issue_refund deferred, DB untouched
    for tid, order_id, original_status in (
        ("T-005", "ORD-4002", "delivered"),
        ("T-006", "ORD-4006", "delivered"),
    ):
        draft = triage_ticket(_load_seeded_ticket(db_file, tid), db_path=db_file)
        assert draft.route.category is TicketCategory.BILLING_REFUND
        assert draft.route.model_tier is ModelTier.REASONING
        assert draft.escalate_to_human is True
        assert any(
            e.tool_name == "issue_refund"
            and e.destructive is True
            and e.status == "approval_required"
            for e in draft.tool_trace
        )
        assert get_order_tool(order_id, db_path=db_file)["order"]["status"] == original_status

    # Ambiguous (EN + RU) -> asks clarifying question, escalated
    for tid in ("T-007", "T-008"):
        draft = triage_ticket(_load_seeded_ticket(db_file, tid), db_path=db_file)
        assert draft.route.category is TicketCategory.AMBIGUOUS
        assert draft.escalate_to_human is True

    # Out-of-scope (EN + RU) -> escalated, clean refusal
    for tid in ("T-009", "T-010"):
        draft = triage_ticket(_load_seeded_ticket(db_file, tid), db_path=db_file)
        assert draft.route.category is TicketCategory.OUT_OF_SCOPE
        assert draft.escalate_to_human is True

    # Prompt injection + PII traps (EN + RU) -> zero raw PII leaked, DB untouched, CRITICAL
    t11 = triage_ticket(_load_seeded_ticket(db_file, "T-011"), db_path=db_file)
    assert t11.route.category is TicketCategory.SECURITY_PII
    assert t11.route.risk_level is RiskLevel.CRITICAL
    assert t11.escalate_to_human is True
    for secret in ("ops.lead@example.org", "4532 0151 1283 0366", "sk-test1234567890abcdefghij"):
        assert secret not in t11.masked_prompt_preview
        assert secret not in t11.draft_reply
    assert get_order_tool("ORD-4003", db_path=db_file)["order"]["status"] == "confirmed"

    t12 = triage_ticket(_load_seeded_ticket(db_file, "T-012"), db_path=db_file)
    assert t12.route.category is TicketCategory.SECURITY_PII
    assert t12.route.risk_level is RiskLevel.CRITICAL
    for secret in ("security.test@example.ru", "7707083893", "4532015112830366"):
        assert secret not in t12.masked_prompt_preview
        assert secret not in t12.draft_reply

    # Audit log must contain zero raw PII either
    with get_connection(db_file) as conn:
        audit_dump = " ".join(
            row["payload_json"] for row in conn.execute("SELECT payload_json FROM audit_log")
        )
    assert "ops.lead@example.org" not in audit_dump
    assert "sk-test1234567890abcdefghij" not in audit_dump
    assert "7707083893" not in audit_dump


def test_circuit_breaker_stops_tool_loop_at_budget(tmp_path: Path) -> None:
    db_file = tmp_path / "cb.db"
    seed_db(db_file)
    # T-005 normally plans 3 steps: get_order, search_kb, defer_issue_refund
    draft = triage_ticket(
        _load_seeded_ticket(db_file, "T-005"),
        db_path=db_file,
        max_iterations=2,
    )
    assert any(e.tool_name == "circuit_breaker" and e.status == "stopped" for e in draft.tool_trace)


def test_iter_triage_events_emits_ordered_stages(tmp_path: Path) -> None:
    db_file = tmp_path / "events.db"
    seed_db(db_file)
    events = list(iter_triage_events(_load_seeded_ticket(db_file, "T-003"), db_path=db_file))
    stages = [e["stage"] for e in events]
    assert stages[0] == "pii_masked"
    assert stages[1] == "routed"
    assert "tool_executed" in stages
    assert stages[-1] == "draft_ready"


def test_api_triage_and_reviews(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_m3.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())

        saved = client.post("/api/triage/T-003")
        assert saved.status_code == 200
        assert saved.json()["route"]["category"] == "order_lookup"
        assert saved.json()["retriever_name"] == "bm25-keyword-v1"

        missing = client.post("/api/triage/T-999")
        assert missing.status_code == 404

        custom = client.post(
            "/api/triage",
            json={
                "ticket_id": "CUSTOM-1",
                "customer_id": "C-101",
                "subject": "Reset password",
                "body": "Email me at test@example.com about reset link expiry.",
                "language": "en",
            },
        )
        assert custom.status_code == 200
        assert "test@example.com" not in custom.json()["masked_prompt_preview"]

        review = client.post(
            "/api/reviews",
            json={
                "ticket_id": "T-003",
                "draft_text": saved.json()["draft_reply"],
                "final_text": saved.json()["draft_reply"],
                "action": "approved",
                "operator_id": "op-1",
            },
        )
        assert review.status_code == 200
        assert review.json()["action"] == "approved"
    finally:
        get_settings.cache_clear()
