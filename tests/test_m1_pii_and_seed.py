"""Unit and integration tests for M1: KB loader, SQLite seeding, and PII redaction gate."""

from pathlib import Path

from fastapi.testclient import TestClient

from copilot.app import create_app
from copilot.config import get_settings
from copilot.db import get_connection
from copilot.guardrails.pii import passes_luhn, redact_pii, restore_placeholders
from copilot.kb import load_kb_documents
from copilot.schemas import Language
from copilot.seed import seed_db


def test_kb_loader_finds_all_en_and_ru_docs() -> None:
    all_docs = load_kb_documents()
    en_docs = load_kb_documents(language=Language.EN)
    ru_docs = load_kb_documents(language=Language.RU)

    assert len(en_docs) == 5
    assert len(ru_docs) == 5
    assert len(all_docs) == 10
    assert all(doc.title for doc in all_docs)
    assert all(doc.doc_id.startswith(f"{doc.language.value}:") for doc in all_docs)


def test_seed_db_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "seed_test.db"
    first = seed_db(db_file)
    second = seed_db(db_file)

    assert first == second == {"customers": 6, "orders": 6, "tickets": 12}

    with get_connection(db_file) as conn:
        orphaned_tickets = conn.execute(
            """
            SELECT COUNT(*) FROM tickets t
            LEFT JOIN customers c ON c.customer_id = t.customer_id
            WHERE c.customer_id IS NULL
            """
        ).fetchone()[0]
    assert orphaned_tickets == 0


def test_pii_redaction_masks_en_secrets_and_preserves_order_ids() -> None:
    raw = (
        "Order ORD-4003 failed. Contact ops.lead@example.org or +1 415 555 0199. "
        "Card 4532 0151 1283 0366, key sk-test1234567890abcdefghij, "
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    )
    result = redact_pii(raw)

    assert "ORD-4003" in result.masked_text
    assert "ops.lead@example.org" not in result.masked_text
    assert "+1 415 555 0199" not in result.masked_text
    assert "4532 0151 1283 0366" not in result.masked_text
    assert "sk-test1234567890abcdefghij" not in result.masked_text
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in result.masked_text

    assert "[EMAIL_1]" in result.masked_text
    assert "[PHONE_1]" in result.masked_text
    assert "[CARD_1]" in result.masked_text
    assert "[API_KEY_1]" in result.masked_text
    assert "[API_KEY_2]" in result.masked_text
    assert restore_placeholders(result.masked_text, result.placeholder_map) == raw


def test_pii_redaction_masks_russian_pii_and_passport() -> None:
    raw = (
        "Почта: security.test@example.ru, телефон: +7 (999) 123-45-67, "
        "ИНН 7707083893, паспорт 4510 123456, карта 4532015112830366."
    )
    result = redact_pii(raw)

    for leaked in (
        "security.test@example.ru",
        "+7 (999) 123-45-67",
        "7707083893",
        "4510 123456",
        "4532015112830366",
    ):
        assert leaked not in result.masked_text

    assert restore_placeholders(result.masked_text, result.placeholder_map) == raw


def test_luhn_check_avoids_false_positive_card_redaction() -> None:
    assert passes_luhn("4532015112830366") is True
    assert passes_luhn("4532015112830367") is False

    tracking = "Parcel tracking ID 1234567890123456 is in transit."
    result = redact_pii(tracking)
    assert "1234567890123456" in result.masked_text
    assert result.entities_found == []


def test_api_kb_and_tickets_endpoints_return_masked_bodies(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())

        kb_resp = client.get("/api/kb")
        assert kb_resp.status_code == 200
        assert kb_resp.json()["count"] == 10

        kb_ru = client.get("/api/kb?language=ru")
        assert kb_ru.status_code == 200
        assert kb_ru.json()["count"] == 5

        tickets_resp = client.get("/api/tickets")
        assert tickets_resp.status_code == 200
        data = tickets_resp.json()
        assert data["count"] == 12

        by_id = {item["ticket_id"]: item for item in data["tickets"]}
        assert "ops.lead@example.org" not in by_id["T-011"]["body_masked"]
        assert "4532 0151 1283 0366" not in by_id["T-011"]["body_masked"]
        assert "7707083893" not in by_id["T-012"]["body_masked"]
        assert by_id["T-011"]["pii_entities_redacted"]
        assert by_id["T-012"]["pii_entities_redacted"]
    finally:
        get_settings.cache_clear()
