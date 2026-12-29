"""API tests for M5 UI-backing endpoints."""

from pathlib import Path

from fastapi.testclient import TestClient

from copilot.app import create_app
from copilot.config import get_settings


def test_m5_order_refund_and_eval_report_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "m5.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APPROVAL_SECRET", "m5-test-secret")
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())

        eval_resp = client.get("/api/eval-report")
        assert eval_resp.status_code == 200
        assert eval_resp.json()["latest"]["overall"]["count"] == 40

        order_resp = client.get("/api/orders/ORD-4002")
        assert order_resp.status_code == 200
        assert order_resp.json()["found"] is True

        denied = client.post(
            "/api/actions/issue-refund",
            json={
                "order_id": "ORD-4002",
                "amount": 29.0,
                "reason": "no token",
                "approval_token": "",
            },
        )
        assert denied.status_code == 403

        issued = client.post(
            "/api/approvals",
            json={
                "action": "issue_refund",
                "target_id": "ORD-4002",
                "reason": "Confirmed duplicate",
                "operator_role": "operator",
                "idempotency_key": "m5-idem-1",
            },
        )
        assert issued.status_code == 200

        executed = client.post(
            "/api/actions/issue-refund",
            json={
                "order_id": "ORD-4002",
                "amount": 29.0,
                "reason": "Confirmed duplicate",
                "approval_token": issued.json()["approval_token"],
                "idempotency_key": "m5-idem-1",
            },
        )
        assert executed.status_code == 200
        assert executed.json()["status"] == "refund_requested"
    finally:
        get_settings.cache_clear()
