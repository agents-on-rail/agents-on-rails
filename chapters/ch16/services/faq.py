"""The FAQ: about a dozen short answers, searched by simple keyword overlap."""

from __future__ import annotations

import json
import re
from pathlib import Path

FAQ = json.loads((Path(__file__).parent / "faq.json").read_text(encoding="utf-8"))
_WORD = re.compile(r"[a-z']+")
_STOP = {
    "a",
    "an",
    "the",
    "i",
    "my",
    "is",
    "do",
    "you",
    "it",
    "to",
    "of",
    "for",
    "how",
    "what",
    "can",
    "does",
    "with",
    "in",
    "on",
    "and",
    "or",
    "me",
    "your",
    "will",
    "not",
    "be",
}


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}


def search(question: str, limit: int = 2) -> list[dict]:
    """Return up to `limit` FAQ entries that share the most words with the question."""
    asked = _words(question)
    scored = [(len(asked & _words(e["q"] + " " + e["a"])), e) for e in FAQ]
    scored = [(s, e) for s, e in scored if s > 0]
    scored.sort(key=lambda se: se[0], reverse=True)
    return [e for _, e in scored[:limit]]
