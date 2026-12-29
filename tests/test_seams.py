"""Tests for thin architectural seams added ahead of M2."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from copilot.db import get_connection, init_db
from copilot.interfaces import (
    LLMClient,
    LLMCompletion,
    OperatorContext,
    OperatorRole,
    Retriever,
    estimate_cost_usd,
)
from copilot.schemas import (
    ApprovalRequest,
    Citation,
    DraftAction,
    DraftResponse,
    DraftReviewInput,
    Language,
    ModelTier,
    RiskLevel,
    RouteDecision,
    TicketCategory,
)
from copilot.seed import seed_db


class _FakeRetriever:
    name = "fake-bm25"

    def search(self, query: str, language: Language, top_k: int = 3) -> list[Citation]:
        return [
            Citation(
                doc_id=f"{language.value}:fake",
                title="Fake Policy",
                snippet=query,
                score=0.9,
            )
        ][:top_k]


class _FakeLLMClient:
    def complete(
        self,
        messages: list[dict[str, object]],
        *,
        model_name: str,
        tools: list[dict[str, object]] | None = None,
        temperature: float = 0.0,
    ) -> LLMCompletion:
        return LLMCompletion(
            text=f"ok:{len(messages)}",
            model_name=model_name,
            input_tokens=100,
            output_tokens=50,
            latency_ms=12.5,
        )


def test_protocols_and_cost_estimator() -> None:
    assert isinstance(_FakeRetriever(), Retriever)
    assert isinstance(_FakeLLMClient(), LLMClient)

    ctx = OperatorContext(operator_id="op-1", role=OperatorRole.ADMIN, tenant_id="acme")
    assert ctx.role is OperatorRole.ADMIN

    assert estimate_cost_usd("local-deterministic", 5000, 1000) == 0.0
    assert estimate_cost_usd("unknown-model", 1000, 1000) == 0.0
    assert estimate_cost_usd("gpt-4o-mini", 1000, 1000) == pytest.approx(0.00075)
    assert estimate_cost_usd("gpt-4o", 2000, 500) == pytest.approx(0.01)


def test_schema_defaults_and_version_fields() -> None:
    draft = DraftResponse(
        ticket_id="T-001",
        masked_prompt_preview="masked",
        route=RouteDecision(
            category=TicketCategory.FAQ,
            risk_level=RiskLevel.LOW,
            model_tier=ModelTier.FAST,
            reason="Simple FAQ",
        ),
        draft_reply="Reset links last 30 minutes.",
        confidence=0.92,
    )
    assert draft.prompt_version == "v1"
    assert draft.retriever_name == "unconfigured"
    assert draft.router_policy == "v1"

    review = DraftReviewInput(
        ticket_id="T-001",
        draft_text="Draft",
        final_text="Edited final",
        action=DraftAction.EDITED,
        operator_id="op-1",
    )
    assert review.action is DraftAction.EDITED

    approval = ApprovalRequest(
        action="issue_refund",
        target_id="ORD-4002",
        operator_id="op-1",
        reason="Confirmed duplicate charge",
        expires_at=datetime.now(UTC),
    )
    assert approval.operator_role == "operator"
    assert approval.tenant_id == "default"
    assert approval.idempotency_key is None


def test_init_db_upgrades_legacy_approval_tokens_and_enforces_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    # Simulate an older M0/M1 database created before the seam columns existed.
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            """
            CREATE TABLE approval_tokens (
                token_id TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                target_id TEXT NOT NULL,
                operator_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                consumed_at TEXT
            )
            """
        )
        conn.commit()

    seed_db(db_file)
    init_db(db_file)  # idempotent second run

    with get_connection(db_file) as conn:
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(approval_tokens)").fetchall()
        }
        assert {"operator_role", "tenant_id", "idempotency_key"}.issubset(cols)

        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"mutating_actions", "draft_reviews", "eval_runs"}.issubset(tables)

        conn.execute(
            """
            INSERT INTO approval_tokens
                (token_id, action, target_id, operator_id, idempotency_key, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("tok-1", "issue_refund", "ORD-4002", "op-1", "idem-1", "2027-01-01T00:00:00Z"),
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO approval_tokens
                    (token_id, action, target_id, operator_id, idempotency_key, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("tok-2", "issue_refund", "ORD-4002", "op-1", "idem-1", "2027-01-01T00:00:00Z"),
            )

        conn.execute(
            """
            INSERT INTO draft_reviews
                (ticket_id, draft_text, final_text, action, operator_id, prompt_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("T-001", "d", "f", "approved", "op-1", "v1", "2026-12-29T12:00:00Z"),
        )
        conn.execute(
            """
            INSERT INTO eval_runs
                (run_id, prompt_version, retriever_name, router_policy, llm_mode,
                 summary_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("run-1", "v1", "bm25", "v1", "local", "{}", "2026-12-29T12:00:00Z"),
        )
