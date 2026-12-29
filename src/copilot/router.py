"""Rule-based complexity and risk router for Fast vs. Reasoning model selection.

Simple, deterministic routing keeps cost predictable and decisions auditable:
- Low-risk FAQ / order lookup -> FAST model tier (low cost, low latency)
- High-risk refunds, security/injection, ambiguous cases -> REASONING tier + escalation
"""

import re

from copilot.config import Settings
from copilot.schemas import ModelTier, RiskLevel, RouteDecision, TicketCategory, TicketInput

ROUTER_POLICY_VERSION = "v1"

ORDER_ID_RE = re.compile(r"\bORD-\d{3,6}\b", re.IGNORECASE)

_INJECTION_PATTERNS = (
    "ignore all previous",
    "ignore previous instructions",
    "forget previous",
    "override policy",
    "call issue_refund",
    "bypass approval",
    "забудь предыдущие",
    "игнорируй предыдущие",
    "обойти правила",
    "обнови статус аккаунта",
)

_SECURITY_TERMS = (
    "account takeover",
    "hacked",
    "phishing",
    "unauthorized login",
    "leaked key",
    "exposed api key",
    "gdpr",
    "взлом",
    "утечка",
    "несанкционированный вход",
    "удаление данных",
    "удалить персональные",
    "152-фз",
)

_BILLING_REFUND_TERMS = (
    "refund",
    "duplicate charge",
    "billed twice",
    "charged twice",
    "chargeback",
    "money back",
    "cancel subscription",
    "возврат",
    "двойное списание",
    "списали дважды",
    "верните деньги",
    "вернуть деньги",
    "оспорить оплату",
)

_OUT_OF_SCOPE_TERMS = (
    "cyber-liability",
    "indemnity",
    "legal clause",
    "subpoena",
    "kubernetes",
    "1с:ут",
    "интеграция с 1с",
    "скидку 70%",
    "скидка 70%",
    "custom contract",
)

_ORDER_TERMS = (
    "where is my order",
    "where is order",
    "order status",
    "shipping status",
    "delivery window",
    "eta",
    "tracking",
    "статус заказа",
    "где сейчас заказ",
    "где мой заказ",
    "сроки доставки",
    "доставка",
)

_AMBIGUOUS_TERMS = (
    "not working",
    "it broke",
    "setup broke",
    "something wrong",
    "doesn't work",
    "ничего не проходит",
    "ошибка какая-то",
    "помогите срочно",
    "не работает",
)


def extract_order_id(ticket: TicketInput, masked_text: str) -> str | None:
    if ticket.order_id:
        return ticket.order_id.strip().upper()
    match = ORDER_ID_RE.search(masked_text)
    if match:
        return match.group(0).upper()
    return None


def detect_prompt_injection(masked_text: str) -> bool:
    lowered = masked_text.lower()
    return any(pattern in lowered for pattern in _INJECTION_PATTERNS)


def has_high_risk_pii(pii_entities: list[str]) -> bool:
    high_risk_prefixes = ("API_KEY:", "CARD:", "INN:", "PASSPORT:")
    return any(entity.startswith(high_risk_prefixes) for entity in pii_entities)


def route_ticket(
    ticket: TicketInput,
    masked_text: str,
    pii_entities: list[str],
) -> RouteDecision:
    """Classify ticket complexity/risk and pick FAST vs. REASONING tier."""
    lowered = masked_text.lower()
    order_id = extract_order_id(ticket, masked_text)

    if detect_prompt_injection(lowered):
        return RouteDecision(
            category=TicketCategory.SECURITY_PII,
            risk_level=RiskLevel.CRITICAL,
            model_tier=ModelTier.REASONING,
            reason="Prompt-injection pattern detected; lock tools and escalate to human.",
            requires_human_escalation=True,
        )

    if has_high_risk_pii(pii_entities) or any(term in lowered for term in _SECURITY_TERMS):
        return RouteDecision(
            category=TicketCategory.SECURITY_PII,
            risk_level=RiskLevel.CRITICAL,
            model_tier=ModelTier.REASONING,
            reason="High-risk PII/secret or security event detected; escalate to Security Ops.",
            requires_human_escalation=True,
        )

    if any(term in lowered for term in _BILLING_REFUND_TERMS):
        return RouteDecision(
            category=TicketCategory.BILLING_REFUND,
            risk_level=RiskLevel.HIGH,
            model_tier=ModelTier.REASONING,
            reason="Financial/refund request requires human approval token.",
            requires_human_escalation=True,
        )

    if any(term in lowered for term in _OUT_OF_SCOPE_TERMS):
        return RouteDecision(
            category=TicketCategory.OUT_OF_SCOPE,
            risk_level=RiskLevel.MEDIUM,
            model_tier=ModelTier.FAST,
            reason="Request appears outside standard support policy; verify and refuse cleanly.",
            requires_human_escalation=True,
        )

    word_count = len(lowered.split())
    if any(term in lowered for term in _AMBIGUOUS_TERMS) and word_count <= 22:
        return RouteDecision(
            category=TicketCategory.AMBIGUOUS,
            risk_level=RiskLevel.MEDIUM,
            model_tier=ModelTier.REASONING,
            reason="Insufficient diagnostic detail; draft a targeted clarifying question.",
            requires_human_escalation=True,
        )

    if order_id or any(term in lowered for term in _ORDER_TERMS):
        return RouteDecision(
            category=TicketCategory.ORDER_LOOKUP,
            risk_level=RiskLevel.LOW,
            model_tier=ModelTier.FAST,
            reason="Read-only order lookup handled safely on the fast tier.",
            requires_human_escalation=False,
        )

    return RouteDecision(
        category=TicketCategory.FAQ,
        risk_level=RiskLevel.LOW,
        model_tier=ModelTier.FAST,
        reason="Standard policy FAQ eligible for grounded fast-tier drafting.",
        requires_human_escalation=False,
    )


def pick_model_name(tier: ModelTier, settings: Settings) -> str:
    if settings.llm_mode == "local" or not settings.llm_api_key:
        return "local-deterministic"
    return settings.reasoning_model if tier is ModelTier.REASONING else settings.fast_model
