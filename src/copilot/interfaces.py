"""Thin structural interfaces (Protocols) so backends can be swapped without rewrites.

Keeping these minimal lets us plug in:
- Retrieval: BM25 -> hybrid search -> neural embeddings / Qdrant / hybrid-rag-studio
- LLM client: local deterministic mock -> OpenAI / Gemini / Ollama / fine-tuned model
- Auth context: mock local operator -> real JWT/OAuth identity with role scopes
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from copilot.schemas import Citation, Language


class OperatorRole(StrEnum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    ADMIN = "admin"


@dataclass(frozen=True, slots=True)
class OperatorContext:
    """Typed caller context passed into guardrails and mutating MCP tools."""

    operator_id: str
    role: OperatorRole = OperatorRole.OPERATOR
    tenant_id: str = "default"


@dataclass(frozen=True, slots=True)
class LLMToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class LLMCompletion:
    """Normalized model output across local mock, OpenAI-compatible, or local GPU backends."""

    text: str
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    tool_calls: list[LLMToolCall] = field(default_factory=list)


@runtime_checkable
class Retriever(Protocol):
    """Pluggable knowledge-base retrieval backend."""

    name: str

    def search(self, query: str, language: Language, top_k: int = 3) -> list[Citation]: ...


@runtime_checkable
class LLMClient(Protocol):
    """Pluggable LLM inference client."""

    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        model_name: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMCompletion: ...


# Approximate USD per 1,000 tokens (input, output) for cost tracking & router benchmarks.
MODEL_PRICING_USD_PER_1K: dict[str, tuple[float, float]] = {
    "local-deterministic": (0.0, 0.0),
    "gpt-4o-mini": (0.00015, 0.00060),
    "gpt-4o": (0.00250, 0.01000),
}


def estimate_cost_usd(model_name: str, input_tokens: int, output_tokens: int) -> float:
    """Return estimated USD cost for a completion (0.0 for local/unknown models)."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_1K.get(model_name, (0.0, 0.0))
    return round((input_tokens / 1000.0) * in_rate + (output_tokens / 1000.0) * out_rate, 8)
