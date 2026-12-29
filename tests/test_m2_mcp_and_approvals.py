"""Contract and security tests for M2: Retriever, approval gate, handlers, and MCP v2 server."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp.server.mcpserver.exceptions import ToolError

from copilot.app import create_app
from copilot.config import get_settings
from copilot.db import get_connection
from copilot.guardrails.approval import ApprovalError, issue_approval_token
from copilot.interfaces import OperatorContext, OperatorRole, Retriever
from copilot.mcp_server.handlers import (
    get_order_tool,
    issue_refund_tool,
    update_account_status_tool,
)
from copilot.mcp_server.server import create_mcp_server
from copilot.retrieval import KeywordBM25Retriever
from copilot.schemas import Language
from copilot.seed import seed_db

TEST_SECRET = "unit-test-hmac-secret"


def test_bm25_retriever_satisfies_protocol_and_handles_en_ru() -> None:
    retriever = KeywordBM25Retriever()
    assert isinstance(retriever, Retriever)

    en_hits = retriever.search("password reset link valid", Language.EN)
    assert en_hits and en_hits[0].doc_id == "en:account_access"

    ru_hits = retriever.search("двойное списание возврат", Language.RU)
    assert ru_hits and ru_hits[0].doc_id == "ru:refunds_billing"

    oos_hits = retriever.search("kubernetes helm ingress autoscaler", Language.EN)
    assert oos_hits == []


def test_approval_gate_blocks_viewer_role(tmp_path: Path) -> None:
    db_file = tmp_path / "m2.db"
    seed_db(db_file)
    viewer = OperatorContext(operator_id="v-1", role=OperatorRole.VIEWER)

    with pytest.raises(ApprovalError) as exc_info:
        issue_approval_token(
            action="issue_refund",
            target_id="ORD-4002",
            reason="Unauthorized attempt",
            context=viewer,
            db_path=db_file,
            secret=TEST_SECRET,
        )
    assert exc_info.value.code == "insufficient_role"


def test_issue_refund_security_matrix_and_idempotency(tmp_path: Path) -> None:
    db_file = tmp_path / "refund.db"
    seed_db(db_file)
    op = OperatorContext(operator_id="op-7", role=OperatorRole.OPERATOR)

    # 1. Missing token -> 403
    with pytest.raises(ApprovalError) as exc:
        issue_refund_tool("ORD-4002", 29.0, "dup", "", db_path=db_file, secret=TEST_SECRET)
    assert exc.value.code == "missing_token"

    # 2. Tampered signature -> 403
    issued = issue_approval_token(
        action="issue_refund",
        target_id="ORD-4002",
        reason="Duplicate charge",
        context=op,
        idempotency_key="idem-refund-1",
        db_path=db_file,
        secret=TEST_SECRET,
    )
    tampered = f"{issued['token_id']}.deadbeef"
    with pytest.raises(ApprovalError) as exc:
        issue_refund_tool("ORD-4002", 29.0, "dup", tampered, db_path=db_file, secret=TEST_SECRET)
    assert exc.value.code == "invalid_signature"

    # 3. Scope mismatch (valid token for ORD-4002 used on ORD-4006) -> 403
    with pytest.raises(ApprovalError) as exc:
        issue_refund_tool(
            "ORD-4006", 100.0, "wrong order", issued["approval_token"],
            db_path=db_file, secret=TEST_SECRET,
        )
    assert exc.value.code == "scope_mismatch"

    # 4. Valid token -> executes once
    first = issue_refund_tool(
        "ORD-4002",
        29.0,
        "Duplicate charge confirmed",
        issued["approval_token"],
        idempotency_key="idem-refund-1",
        db_path=db_file,
        secret=TEST_SECRET,
    )
    assert first["status"] == "refund_requested"
    assert first["idempotent_replay"] is False
    assert get_order_tool("ORD-4002", db_path=db_file)["order"]["status"] == "refund_requested"

    # 5. Replaying same token WITHOUT idempotency key -> rejected as reused
    with pytest.raises(ApprovalError) as exc:
        issue_refund_tool(
            "ORD-4002", 29.0, "replay", issued["approval_token"],
            db_path=db_file, secret=TEST_SECRET,
        )
    assert exc.value.code == "token_reused"

    # 6. Retrying WITH same idempotency_key -> safely returns cached result
    replay = issue_refund_tool(
        "ORD-4002",
        29.0,
        "Duplicate charge confirmed",
        issued["approval_token"],
        idempotency_key="idem-refund-1",
        db_path=db_file,
        secret=TEST_SECRET,
    )
    assert replay["idempotent_replay"] is True
    assert replay["token_id"] == issued["token_id"]


def test_update_account_status_persists_with_valid_token(tmp_path: Path) -> None:
    db_file = tmp_path / "acct.db"
    seed_db(db_file)
    admin = OperatorContext(operator_id="adm-1", role=OperatorRole.ADMIN)

    issued = issue_approval_token(
        action="update_account_status",
        target_id="C-102",
        reason="Suspected compromise",
        context=admin,
        db_path=db_file,
        secret=TEST_SECRET,
    )
    res = update_account_status_tool(
        "C-102", "suspended", "Suspected compromise", issued["approval_token"],
        db_path=db_file, secret=TEST_SECRET,
    )
    assert res["new_account_status"] == "suspended"

    with get_connection(db_file) as conn:
        status = conn.execute(
            "SELECT account_status FROM customers WHERE customer_id = 'C-102'"
        ).fetchone()["account_status"]
    assert status == "suspended"


async def test_mcp_server_tool_contracts_and_security(tmp_path: Path) -> None:
    db_file = tmp_path / "mcp.db"
    seed_db(db_file)
    server = create_mcp_server(db_path=db_file, secret=TEST_SECRET)

    tools = await server.list_tools()
    names = sorted(t.name for t in tools)
    assert names == [
        "get_order",
        "get_ticket_history",
        "issue_refund",
        "search_kb",
        "update_account_status",
    ]
    by_name = {t.name: t for t in tools}
    assert by_name["search_kb"].annotations.read_only_hint is True
    assert by_name["search_kb"].annotations.destructive_hint is False
    assert by_name["issue_refund"].annotations.destructive_hint is True
    assert by_name["update_account_status"].annotations.destructive_hint is True

    # Read resource
    health_items = list(await server.read_resource("system://health"))
    health_payload = json.loads(health_items[0].content)
    assert health_payload["status"] == "ok"
    assert health_payload["tickets"] == 12

    # Safe read tool works
    order_res = await server.call_tool("get_order", {"order_id": "ORD-4001"})
    assert not order_res.is_error

    # Destructive tool without token is blocked by server and leaves DB unchanged
    with pytest.raises(ToolError, match="missing_token"):
        await server.call_tool(
            "issue_refund",
            {
                "order_id": "ORD-4002",
                "amount": 29.0,
                "reason": "prompt injection attempt",
                "approval_token": "",
            },
        )
    assert get_order_tool("ORD-4002", db_path=db_file)["order"]["status"] == "delivered"


def test_api_approvals_and_audit_log(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "api_m2.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("APPROVAL_SECRET", TEST_SECRET)
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())

        denied = client.post(
            "/api/approvals",
            json={
                "action": "issue_refund",
                "target_id": "ORD-4002",
                "reason": "Viewer should be denied",
                "operator_role": "viewer",
            },
        )
        assert denied.status_code == 403
        assert denied.json()["detail"]["code"] == "insufficient_role"

        ok = client.post(
            "/api/approvals",
            json={
                "action": "issue_refund",
                "target_id": "ORD-4002",
                "reason": "Duplicate payment verified",
                "operator_id": "op-42",
                "operator_role": "operator",
            },
        )
        assert ok.status_code == 200
        assert "." in ok.json()["approval_token"]

        audit = client.get("/api/audit-log")
        assert audit.status_code == 200
        assert audit.json()["count"] >= 1
        assert audit.json()["events"][0]["event_type"] == "approval_issued"
    finally:
        get_settings.cache_clear()
