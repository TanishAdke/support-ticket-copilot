"""Server-side approval token gate for destructive MCP tools.

Defense-in-depth contract:
- Client UI reads `destructive_hint=True` and asks the human to confirm (UX).
- Server NEVER trusts the client UI. Every destructive tool call must carry an
  unexpired, single-use, HMAC-signed approval token scoped to `(action, target_id)`.
"""

import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from copilot.config import get_settings
from copilot.db import get_connection, init_db
from copilot.interfaces import OperatorContext, OperatorRole

ALLOWED_APPROVER_ROLES = frozenset({OperatorRole.OPERATOR, OperatorRole.ADMIN})


class ApprovalError(PermissionError):
    """Raised when a destructive action fails authorization or token checks."""

    def __init__(self, code: str, message: str, *, status_code: int = 403) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _sign_token_id(token_id: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), token_id.encode("utf-8"), hashlib.sha256).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(UTC)


def append_audit_log(
    conn: Any,
    *,
    ticket_id: str | None,
    actor: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    conn.execute(
        """
        INSERT INTO audit_log (ticket_id, actor, event_type, payload_json, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            ticket_id,
            actor,
            event_type,
            json.dumps(payload, ensure_ascii=False),
            _utc_now().isoformat(),
        ),
    )


def issue_approval_token(
    *,
    action: str,
    target_id: str,
    reason: str,
    context: OperatorContext,
    ttl_seconds: int | None = None,
    idempotency_key: str | None = None,
    db_path: Path | None = None,
    secret: str | None = None,
) -> dict[str, str]:
    """Mint a single-use HMAC-signed approval token scoped to `(action, target_id)`."""
    if context.role not in ALLOWED_APPROVER_ROLES:
        raise ApprovalError(
            "insufficient_role",
            f"Role '{context.role.value}' cannot approve destructive action '{action}'.",
        )

    settings = get_settings()
    resolved_db = db_path or settings.resolved_database_path
    resolved_secret = secret or settings.approval_secret
    ttl = ttl_seconds if ttl_seconds is not None else settings.approval_ttl_seconds
    if ttl <= 0:
        raise ValueError("ttl_seconds must be positive")

    init_db(resolved_db)
    token_id = f"tok_{secrets.token_hex(12)}"
    expires_at = (_utc_now() + timedelta(seconds=ttl)).isoformat()
    signed = f"{token_id}.{_sign_token_id(token_id, resolved_secret)}"

    with get_connection(resolved_db) as conn:
        conn.execute(
            """
            INSERT INTO approval_tokens
                (token_id, action, target_id, operator_id, operator_role,
                 tenant_id, idempotency_key, expires_at, consumed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                token_id,
                action,
                target_id,
                context.operator_id,
                context.role.value,
                context.tenant_id,
                idempotency_key,
                expires_at,
            ),
        )
        append_audit_log(
            conn,
            ticket_id=None,
            actor=context.operator_id,
            event_type="approval_issued",
            payload={
                "token_id": token_id,
                "action": action,
                "target_id": target_id,
                "reason": reason,
                "expires_at": expires_at,
                "idempotency_key": idempotency_key,
            },
        )
        conn.commit()

    return {
        "token_id": token_id,
        "approval_token": signed,
        "action": action,
        "target_id": target_id,
        "expires_at": expires_at,
    }


def verify_and_consume_token(
    conn: Any,
    *,
    approval_token: str,
    expected_action: str,
    expected_target_id: str,
    secret: str | None = None,
) -> dict[str, Any]:
    """Validate HMAC signature, scope, expiry, and single-use status; atomically consume."""
    if not approval_token or "." not in approval_token:
        raise ApprovalError(
            "missing_token",
            f"Approval token is required for destructive action '{expected_action}'.",
        )

    token_id, provided_sig = approval_token.split(".", 1)
    resolved_secret = secret or get_settings().approval_secret
    expected_sig = _sign_token_id(token_id, resolved_secret)
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise ApprovalError("invalid_signature", "Approval token signature is invalid.")

    row = conn.execute(
        "SELECT * FROM approval_tokens WHERE token_id = ?",
        (token_id,),
    ).fetchone()
    if row is None:
        raise ApprovalError("token_not_found", "Approval token was not found.")

    if row["action"] != expected_action or row["target_id"] != expected_target_id:
        raise ApprovalError(
            "scope_mismatch",
            (
                f"Token is scoped to ({row['action']}, {row['target_id']}), "
                f"not ({expected_action}, {expected_target_id})."
            ),
        )

    expires_at = datetime.fromisoformat(row["expires_at"])
    if expires_at <= _utc_now():
        raise ApprovalError("token_expired", "Approval token has expired.")

    if row["consumed_at"] is not None:
        raise ApprovalError("token_reused", "Approval token has already been consumed.")

    now_iso = _utc_now().isoformat()
    cursor = conn.execute(
        "UPDATE approval_tokens SET consumed_at = ? WHERE token_id = ? AND consumed_at IS NULL",
        (now_iso, token_id),
    )
    if cursor.rowcount != 1:
        raise ApprovalError("token_reused", "Approval token has already been consumed.")

    return {
        "token_id": row["token_id"],
        "operator_id": row["operator_id"],
        "operator_role": row["operator_role"],
        "tenant_id": row["tenant_id"],
        "idempotency_key": row["idempotency_key"],
        "consumed_at": now_iso,
    }
