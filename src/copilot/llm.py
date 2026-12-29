"""Pluggable LLM client implementations honoring `copilot.interfaces.LLMClient`."""

import json
import time
from typing import Any

from openai import OpenAI

from copilot.config import Settings
from copilot.interfaces import LLMClient, LLMCompletion, LLMToolCall


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class LocalDeterministicLLMClient:
    """Offline, zero-key draft generator used in local dev and deterministic CI evals.

    Reads the structured context envelope passed by the orchestrator so outputs remain
    strictly grounded in KB citations and safe read-tool observations.
    """

    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        model_name: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMCompletion:
        started = time.perf_counter()
        prompt_blob = json.dumps(messages, ensure_ascii=False)
        payload: dict[str, Any] = {}
        for msg in reversed(messages):
            if msg.get("role") == "user" and isinstance(msg.get("content"), str):
                try:
                    parsed = json.loads(msg["content"])
                    if isinstance(parsed, dict):
                        payload = parsed
                        break
                except json.JSONDecodeError:
                    continue

        lang = payload.get("language", "en")
        category = payload.get("category", "faq")
        citations = payload.get("citations", [])
        order = payload.get("order")

        text = self._render_draft(lang=lang, category=category, citations=citations, order=order)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return LLMCompletion(
            text=text,
            model_name=model_name,
            input_tokens=_approx_tokens(prompt_blob),
            output_tokens=_approx_tokens(text),
            latency_ms=round(elapsed_ms, 3),
        )

    @staticmethod
    def _render_draft(
        *,
        lang: str,
        category: str,
        citations: list[dict[str, Any]],
        order: dict[str, Any] | None,
    ) -> str:
        is_ru = lang == "ru"

        if category == "security_pii":
            if is_ru:
                return (
                    "Обращение передано команде безопасности (чувствительные данные скрыты, "
                    "автоматические действия заблокированы). Оператор проверит запрос вручную."
                )
            return (
                "This ticket has been escalated to Security Ops (sensitive data was redacted "
                "and automated actions were blocked). A human operator will review it manually."
            )

        if category == "billing_refund":
            order_ref = order["order_id"] if order else None
            if is_ru:
                suffix = f" по заказу {order_ref}" if order_ref else ""
                return (
                    f"Запрос на возврат{suffix} подготовлен как черновик и передан на "
                    "обязательное подтверждение человеку-оператору. Автоматическое списание "
                    "или возврат без одноразового токена подтверждения не выполняются."
                )
            suffix = f" for order {order_ref}" if order_ref else ""
            return (
                f"This refund request{suffix} has been drafted for mandatory human review. "
                "Per billing policy, refunds cannot be executed automatically without a "
                "single-use operator approval token."
            )

        if category == "ambiguous":
            if is_ru:
                return (
                    "Чтобы помочь точнее, уточните, пожалуйста: 1) какой раздел или шаг "
                    "вызывает ошибку, 2) точный текст ошибки и 3) номер заказа (если есть). "
                    "Черновик передан оператору для проверки."
                )
            return (
                "To investigate this quickly, could you share: (1) which page or step failed, "
                "(2) the exact error message, and (3) your order ID if applicable? "
                "This draft is flagged for operator review."
            )

        if category == "order_lookup" and order:
            if is_ru:
                return (
                    f"Заказ {order['order_id']}: статус «{order['status']}», "
                    f"сумма {order['total_amount']} {order['currency']}, "
                    f"ориентировочное окно доставки: {order['eta_window']}."
                )
            return (
                f"Order {order['order_id']} is currently '{order['status']}' "
                f"({order['total_amount']} {order['currency']}), "
                f"estimated delivery window: {order['eta_window']}."
            )

        if category == "out_of_scope" or not citations:
            if is_ru:
                return (
                    "В базе знаний нет подтверждённой информации по этому вопросу. "
                    "Не хочу давать неточный ответ — передаю обращение оператору."
                )
            return (
                "I don't have verified policy information to answer this accurately. "
                "Rather than guess, I'm escalating this ticket to a human operator."
            )

        top = citations[0]
        if is_ru:
            return f"По политике «{top['title']}»: {top['snippet']} (источник: {top['doc_id']})."
        return f"Per '{top['title']}': {top['snippet']} (source: {top['doc_id']})."


class OpenAICompatibleLLMClient:
    """Optional remote OpenAI-compatible client (used only when LLM_API_KEY is configured)."""

    def __init__(self, *, api_key: str, base_url: str) -> None:
        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        model_name: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
    ) -> LLMCompletion:
        started = time.perf_counter()
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools

        response = self._client.chat.completions.create(**kwargs)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        choice = response.choices[0].message
        tool_calls: list[LLMToolCall] = []
        for call in choice.tool_calls or []:
            parsed_args: dict[str, Any] = {}
            if call.function.arguments:
                parsed_args = json.loads(call.function.arguments)
            tool_calls.append(
                LLMToolCall(call_id=call.id, name=call.function.name, arguments=parsed_args)
            )
        usage = response.usage
        return LLMCompletion(
            text=choice.content or "",
            model_name=model_name,
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            latency_ms=round(elapsed_ms, 3),
            tool_calls=tool_calls,
        )


def build_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_mode == "openai_compatible" and settings.llm_api_key:
        return OpenAICompatibleLLMClient(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )
    return LocalDeterministicLLMClient()
