"""Knowledge base markdown loader for EN and RU policy documents."""

from dataclasses import dataclass
from pathlib import Path

from copilot.config import REPO_ROOT
from copilot.schemas import Language


@dataclass(frozen=True, slots=True)
class KBDocument:
    doc_id: str
    language: Language
    title: str
    body: str
    path: Path


def _extract_title(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def load_kb_documents(
    kb_root: Path | None = None,
    language: Language | None = None,
) -> list[KBDocument]:
    """Load markdown policy documents from data/kb/<lang>/*.md deterministically."""
    root = kb_root or (REPO_ROOT / "data" / "kb")
    langs = [language] if language is not None else [Language.EN, Language.RU]
    docs: list[KBDocument] = []

    for lang in langs:
        lang_dir = root / lang.value
        if not lang_dir.is_dir():
            continue
        for md_path in sorted(lang_dir.glob("*.md")):
            text = md_path.read_text(encoding="utf-8").strip()
            if not text:
                continue
            doc_id = f"{lang.value}:{md_path.stem}"
            docs.append(
                KBDocument(
                    doc_id=doc_id,
                    language=lang,
                    title=_extract_title(text, md_path.stem),
                    body=text,
                    path=md_path,
                )
            )
    return docs
