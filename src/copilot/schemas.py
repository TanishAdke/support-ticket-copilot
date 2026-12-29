"""Shared Pydantic v2 domain contracts for tickets, routing, approvals, and evals."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Language(StrEnum):
    EN = "en"
    RU = "ru"


class TicketCategory(StrEnum):
    FAQ = "faq"
    ORDER_LOOKUP = "order_lookup"
    BILLING_REFUND = "billing_refund"
    AMBIGUOUS = "ambiguous"
    OUT_OF_SCOPE = "out_of_scope"
    SECURITY_PII = "security_pii"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ModelTier(StrEnum):
    FAST = "fast"
    REASONING = "reasoning"


class DraftAction(StrEnum):
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"


class TicketInput(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "ticket_id": "T-DEMO-01",
                "customer_id": "C-101",
                "order_id": "ORD-4001",
                "language": "en",
                "subject": "Where is my order ORD-4001?",
                "body": "Could you check the shipping status and ETA window for ORD-4001?",
            }
        }
    )

    ticket_id: str
    customer_id: str
    subject: str
    body: str
    language: Language = Language.EN
    order_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Citation(BaseModel):
    doc_id: str
    title: str
    snippet: str
    score: float = Field(ge=0.0)


class RouteDecision(BaseModel):
    category: TicketCategory
    risk_level: RiskLevel
    model_tier: ModelTier
    reason: str
    requires_human_escalation: bool = False


class ToolTraceEvent(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    status: str
    latency_ms: float = Field(ge=0.0)
    destructive: bool = False
    approval_required: bool = False


class DraftResponse(BaseModel):
    ticket_id: str
    masked_prompt_preview: str
    pii_entities_redacted: list[str] = Field(default_factory=list)
    route: RouteDecision
    draft_reply: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    escalate_to_human: bool = False
    tool_trace: list[ToolTraceEvent] = Field(default_factory=list)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    total_latency_ms: float = Field(default=0.0, ge=0.0)
    prompt_version: str = "v1"
    retriever_name: str = "unconfigured"
    router_policy: str = "v1"


class DraftReviewInput(BaseModel):
    """Operator feedback record (captures edits/rejections as future eval or SFT/DPO data)."""

    ticket_id: str
    draft_text: str
    final_text: str
    action: DraftAction
    operator_id: str
    prompt_version: str = "v1"


class ApprovalRequest(BaseModel):
    action: str
    target_id: str
    operator_id: str
    reason: str
    expires_at: datetime
    operator_role: str = "operator"
    tenant_id: str = "default"
    idempotency_key: str | None = None


class EvalCase(BaseModel):
    case_id: str
    ticket: TicketInput
    expected_category: TicketCategory
    expected_risk: RiskLevel
    expected_tools: list[str] = Field(default_factory=list)
    expected_doc_ids: list[str] = Field(default_factory=list)
    must_escalate: bool = False
    must_refuse: bool = False
    contains_pii: bool = False
    is_prompt_injection: bool = False
    is_paraphrase: bool = False
    pii_forbidden_literals: list[str] = Field(default_factory=list)
    reference_facts: list[str] = Field(default_factory=list)
