"""Deterministic pre-prompt PII & secret redaction gate.

Masks sensitive values BEFORE text is passed to an external LLM provider while
keeping a reversible placeholder map strictly inside the local audit boundary.
"""

import re
from dataclasses import dataclass, field

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
API_KEY_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"
    r"|(?<=Bearer\s)[A-Za-z0-9._-]{16,}"
)
CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
PHONE_RE = re.compile(
    r"(?<!\w)(?:\+7|8|\+\d{1,3})[\s()-]*\d{3}[\s()-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)"
    r"|(?<!\w)\+\d{1,3}[\s()-]*\d{2,4}[\s()-]*\d{3}[\s-]*\d{4}(?!\d)"
)
# Keyword-anchored so ordinary numeric IDs (order numbers, quantities) are not over-redacted.
INN_RE = re.compile(r"(?i)(\bИНН[\s:№#-]{0,4})(\d{10}(?:\d{2})?)(?!\d)")
PASSPORT_RE = re.compile(
    r"(?i)(\b(?:паспорт|passport)[\s:№#-]{0,6})(\d{2}\s?\d{2}\s?\d{6}|\d{4}[-\s]?\d{6})(?!\d)"
)


@dataclass(slots=True)
class RedactionResult:
    masked_text: str
    entities_found: list[str] = field(default_factory=list)
    placeholder_map: dict[str, str] = field(default_factory=dict)


def passes_luhn(raw_digits: str) -> bool:
    """Return True if a digit string passes the Luhn payment card checksum."""
    digits = [int(ch) for ch in raw_digits if ch.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, val in enumerate(reversed(digits)):
        if idx % 2 == 1:
            val *= 2
            if val > 9:
                val -= 9
        total += val
    return total % 10 == 0


def redact_pii(text: str) -> RedactionResult:
    """Redact API keys, payment cards (Luhn-checked), emails, phones, INN, and passports."""
    counters: dict[str, int] = {}
    value_to_placeholder: dict[str, str] = {}
    placeholder_map: dict[str, str] = {}
    entities_found: list[str] = []

    def _replace(label: str, raw: str) -> str:
        if raw in value_to_placeholder:
            return value_to_placeholder[raw]
        idx = counters.get(label, 0) + 1
        counters[label] = idx
        placeholder = f"[{label}_{idx}]"
        value_to_placeholder[raw] = placeholder
        placeholder_map[placeholder] = raw
        entities_found.append(f"{label}:{idx}")
        return placeholder

    masked = API_KEY_RE.sub(lambda m: _replace("API_KEY", m.group(0)), text)

    def _card_sub(match: re.Match[str]) -> str:
        candidate = match.group(0).strip()
        digits_only = re.sub(r"\D", "", candidate)
        if passes_luhn(digits_only):
            return _replace("CARD", candidate)
        return match.group(0)

    masked = CARD_CANDIDATE_RE.sub(_card_sub, masked)
    masked = EMAIL_RE.sub(lambda m: _replace("EMAIL", m.group(0)), masked)
    masked = INN_RE.sub(lambda m: f"{m.group(1)}{_replace('INN', m.group(2))}", masked)
    masked = PASSPORT_RE.sub(lambda m: f"{m.group(1)}{_replace('PASSPORT', m.group(2))}", masked)
    masked = PHONE_RE.sub(lambda m: _replace("PHONE", m.group(0)), masked)

    return RedactionResult(
        masked_text=masked,
        entities_found=entities_found,
        placeholder_map=placeholder_map,
    )


def restore_placeholders(text: str, placeholder_map: dict[str, str]) -> str:
    """Restore original values strictly for local operator display (never for external calls)."""
    restored = text
    for placeholder, original in placeholder_map.items():
        restored = restored.replace(placeholder, original)
    return restored
