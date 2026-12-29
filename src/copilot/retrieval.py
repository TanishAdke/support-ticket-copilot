"""Bilingual (EN/RU) BM25-style keyword retriever implementing the Retriever Protocol.

Kept dependency-free for instant local startup and deterministic CI tests.
Because it satisfies `copilot.interfaces.Retriever`, it can be swapped later
for `hybrid-rag-studio`, Qdrant, or neural embeddings without changing MCP tools.
"""

import math
import re
from collections import Counter
from pathlib import Path

from copilot.kb import KBDocument, load_kb_documents
from copilot.schemas import Citation, Language

TOKEN_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")

EN_STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "to", "of", "in",
        "on", "for", "and", "or", "with", "at", "by", "from", "as", "it", "this",
        "that", "my", "our", "your", "can", "you", "me", "i", "we", "do", "does",
        "how", "what", "when", "where", "why", "please", "about",
    }
)

RU_STOPWORDS = frozenset(
    {
        "и", "в", "во", "на", "с", "со", "к", "по", "о", "об", "от", "за", "из",
        "для", "не", "ни", "но", "а", "или", "то", "что", "как", "где", "когда",
        "ли", "же", "бы", "мы", "вы", "я", "он", "она", "это", "эти", "мой",
        "ваш", "наш", "мне", "меня", "нам", "пожалуйста", "подскажите", "можно",
    }
)


def _stem_ru(token: str) -> str:
    """Tiny suffix trim for Russian inflection matching (safe, predictable)."""
    if len(token) <= 4:
        return token
    for suffix in (
        "ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ость",
        "ать", "ять", "ить", "еть", "ения", "ение", "ания", "ание",
        "ов", "ев", "ей", "ой", "ий", "ый", "ая", "яя", "ое", "ее",
        "ам", "ям", "ах", "ях", "ом", "ем", "ую", "юю", "а", "я", "о", "е", "ы", "и", "у", "ю",
    ):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[: -len(suffix)]
    return token


def _stem_en(token: str) -> str:
    """Tiny suffix trim for English plurals/verb endings."""
    if len(token) <= 4:
        return token
    for suffix in ("ing", "tion", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[: -len(suffix)]
    return token


def tokenize(text: str, language: Language) -> list[str]:
    """Tokenize EN or RU text with stopword filtering and lightweight stemming."""
    stopwords = RU_STOPWORDS if language is Language.RU else EN_STOPWORDS
    stem = _stem_ru if language is Language.RU else _stem_en
    tokens: list[str] = []
    for raw in TOKEN_RE.findall(text.lower().replace("ё", "е")):
        if len(raw) < 2 or raw in stopwords:
            continue
        tokens.append(stem(raw))
    return tokens


def _best_snippet(doc: KBDocument, query_tokens: set[str], max_lines: int = 3) -> str:
    raw_lines = doc.body.splitlines()
    candidates: list[str] = []
    for idx, raw in enumerate(raw_lines):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("| ---"):
            continue
        # Skip Markdown table header rows (immediately followed by a | --- separator).
        if (
            stripped.startswith("|")
            and idx + 1 < len(raw_lines)
            and raw_lines[idx + 1].strip().startswith("| ---")
        ):
            continue
        candidates.append(stripped.strip(" -|"))

    if not candidates:
        return doc.title

    scored: list[tuple[float, int, str]] = []
    for idx, line in enumerate(candidates):
        line_tokens = set(tokenize(line, doc.language))
        overlap = len(line_tokens & query_tokens)
        has_digits = 0.25 if any(ch.isdigit() for ch in line) else 0.0
        if overlap > 0 or has_digits > 0:
            scored.append((overlap + has_digits, -idx, line))

    if not scored:
        return candidates[0][:260]

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    chosen = [line.replace("**", "").strip() for _, _, line in scored[:max_lines]]
    return " | ".join(chosen)[:420]


class KeywordBM25Retriever:
    """BM25 retriever over EN/RU markdown KB documents."""

    name = "bm25-keyword-v1"

    def __init__(
        self,
        kb_root: Path | None = None,
        *,
        k1: float = 1.35,
        b: float = 0.75,
        min_score: float = 0.15,
    ) -> None:
        self.kb_root = kb_root
        self.k1 = k1
        self.b = b
        self.min_score = min_score

    def search(self, query: str, language: Language, top_k: int = 3) -> list[Citation]:
        docs = load_kb_documents(kb_root=self.kb_root, language=language)
        if not docs or top_k <= 0:
            return []

        query_tokens = tokenize(query, language)
        if not query_tokens:
            return []
        query_set = set(query_tokens)

        tokenized_docs = [tokenize(f"{doc.title}\n{doc.body}", language) for doc in docs]
        doc_freqs: Counter[str] = Counter()
        for tokens in tokenized_docs:
            for term in set(tokens):
                doc_freqs[term] += 1

        n_docs = len(docs)
        avg_dl = sum(len(t) for t in tokenized_docs) / n_docs or 1.0

        scored: list[tuple[float, KBDocument]] = []
        for doc, tokens in zip(docs, tokenized_docs, strict=True):
            tf = Counter(tokens)
            dl = len(tokens)
            score = 0.0
            for term in query_set:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                df = doc_freqs.get(term, 0)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = freq + self.k1 * (1.0 - self.b + self.b * (dl / avg_dl))
                score += idf * (freq * (self.k1 + 1.0)) / denom

            if score >= self.min_score:
                scored.append((score, doc))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        if not scored:
            return []
        top_score = scored[0][0]
        # Drop weak runner-up noise citations (< 25% of top score) when the lead hit is strong.
        filtered = [
            (score, doc) for score, doc in scored if score >= top_score * 0.25
        ][:top_k]
        return [
            Citation(
                doc_id=doc.doc_id,
                title=doc.title,
                snippet=_best_snippet(doc, query_set),
                score=round(score, 4),
            )
            for score, doc in filtered
        ]
