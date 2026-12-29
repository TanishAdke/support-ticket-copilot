"""Thin MCP v2 (`MCPServer`) adapter exposing support-copilot resources and guarded tools.

Run standalone over stdio:
    uv run python -m copilot.mcp_server.server
"""

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from copilot.guardrails.approval import ApprovalError
from copilot.interfaces import Retriever
from copilot.mcp_server.handlers import (
    get_kb_policies_resource,
    get_order_tool,
    get_system_health_resource,
    get_ticket_history_tool,
    get_ticket_schema_resource,
    issue_refund_tool,
    search_kb_tool,
    update_account_status_tool,
)


def create_mcp_server(
    *,
    db_path: Path | None = None,
    kb_root: Path | None = None,
    retriever: Retriever | None = None,
    secret: str | None = None,
) -> MCPServer:
    """Create a configured MCPServer instance (injectable for deterministic tests)."""
    server = MCPServer("support-ticket-copilot")

    read_only = ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
    destructive = ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=False,
    )

    # ------------------------------------------------------------------
    # Resources (passive, read-only URIs)
    # ------------------------------------------------------------------
    @server.resource(
        "kb://policies",
        name="KB Policies Index",
        description="Catalog of English and Russian support policy documents.",
        mime_type="application/json",
    )
    def kb_policies() -> str:
        return json.dumps(get_kb_policies_resource(kb_root=kb_root), ensure_ascii=False)

    @server.resource(
        "ticket://schema",
        name="Ticket Input Schema",
        description="JSON Schema for incoming support tickets.",
        mime_type="application/json",
    )
    def ticket_schema() -> str:
        return json.dumps(get_ticket_schema_resource(), ensure_ascii=False)

    @server.resource(
        "system://health",
        name="System Health",
        description="Current copilot service health and SQLite record counts.",
        mime_type="application/json",
    )
    def system_health() -> str:
        return json.dumps(get_system_health_resource(db_path=db_path), ensure_ascii=False)

    # ------------------------------------------------------------------
    # Safe Read Tools
    # ------------------------------------------------------------------
    @server.tool(
        name="search_kb",
        description="Search the EN/RU support knowledge base and return cited policy snippets.",
        annotations=read_only,
    )
    def search_kb(query: str, language: str = "en", top_k: int = 3) -> dict[str, Any]:
        return search_kb_tool(query, language=language, top_k=top_k, retriever=retriever)

    @server.tool(
        name="get_order",
        description=(
            "Look up an order's status, total amount, currency, and ETA window by order_id."
        ),
        annotations=read_only,
    )
    def get_order(order_id: str) -> dict[str, Any]:
        return get_order_tool(order_id, db_path=db_path)

    @server.tool(
        name="get_ticket_history",
        description="Return recent support tickets for a given customer_id (subjects & statuses).",
        annotations=read_only,
    )
    def get_ticket_history(customer_id: str) -> dict[str, Any]:
        return get_ticket_history_tool(customer_id, db_path=db_path)

    # ------------------------------------------------------------------
    # Destructive Tools (client confirmation hint + server approval token)
    # ------------------------------------------------------------------
    @server.tool(
        name="issue_refund",
        description=(
            "MUTATING: Request a refund on an order. Requires a valid, unexpired, single-use "
            "human approval_token scoped to ('issue_refund', order_id)."
        ),
        annotations=destructive,
    )
    def issue_refund(
        order_id: str,
        amount: float,
        reason: str,
        approval_token: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        try:
            return issue_refund_tool(
                order_id=order_id,
                amount=amount,
                reason=reason,
                approval_token=approval_token,
                idempotency_key=idempotency_key,
                db_path=db_path,
                secret=secret,
            )
        except ApprovalError as exc:
            raise ToolError(f"[{exc.code}] {exc.message}") from exc
        except ValueError as exc:
            raise ToolError(f"[invalid_input] {exc}") from exc

    @server.tool(
        name="update_account_status",
        description=(
            "MUTATING: Change a customer's account status (active/restricted/suspended). "
            "Requires a valid single-use human approval_token scoped to this customer."
        ),
        annotations=destructive,
    )
    def update_account_status(
        customer_id: str,
        status: str,
        reason: str,
        approval_token: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        try:
            return update_account_status_tool(
                customer_id=customer_id,
                status=status,
                reason=reason,
                approval_token=approval_token,
                idempotency_key=idempotency_key,
                db_path=db_path,
                secret=secret,
            )
        except ApprovalError as exc:
            raise ToolError(f"[{exc.code}] {exc.message}") from exc
        except ValueError as exc:
            raise ToolError(f"[invalid_input] {exc}") from exc

    return server


def main() -> None:
    create_mcp_server().run()


if __name__ == "__main__":
    main()
