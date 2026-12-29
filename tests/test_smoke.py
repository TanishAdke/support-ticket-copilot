"""Smoke tests for the M0 foundation."""

from pathlib import Path

from fastapi.testclient import TestClient

from copilot.app import create_app
from copilot.db import get_connection, init_db
from copilot.schemas import (
    EvalCase,
    Language,
    RiskLevel,
    TicketCategory,
    TicketInput,
)


def test_health_and_meta_endpoints() -> None:
    app = create_app()
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] == "ok"
    assert payload["llm_mode"] == "local"

    meta = client.get("/api/meta")
    assert meta.status_code == 200
    assert meta.json()["mode"] == "copilot-draft-only"


def test_sqlite_init_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "test_copilot.db"
    init_db(db_file)
    init_db(db_file)

    with get_connection(db_file) as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

    assert {"customers", "orders", "tickets", "approval_tokens", "audit_log"}.issubset(tables)


def test_eval_case_schema_validates_ru_and_en() -> None:
    case = EvalCase(
        case_id="faq-ru-01",
        ticket=TicketInput(
            ticket_id="T-101",
            customer_id="C-01",
            subject="Не могу войти в аккаунт",
            body="Сколько действует ссылка для сброса пароля?",
            language=Language.RU,
        ),
        expected_category=TicketCategory.FAQ,
        expected_risk=RiskLevel.LOW,
        expected_tools=["search_kb"],
        reference_facts=["30 минут"],
    )
    assert case.ticket.language is Language.RU
    assert case.expected_risk is RiskLevel.LOW
