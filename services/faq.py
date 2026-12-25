"""The FAQ: about a dozen short answers, searched by simple word matching."""

from __future__ import annotations

import json
import re
from pathlib import Path

FAQ = json.loads((Path(__file__).parent / "faq.json").read_text(encoding="utf-8"))
_WORD = re.compile(r"[a-z']+")
# Everyday words that say nothing about the topic.
_STOP = set(
    "a an the i my me you your it we us this that there any no not is am are was be do does "
    "don't will can have has get take sell to of for from in on at with and or if how what "
    "when where which who long much item order".split()
)


def _words(text: str) -> set[str]:
    text = str(text).lower().replace("’", "'")
    return {w for w in _WORD.findall(text) if w not in _STOP}


def search(question: str, limit: int = 2) -> list[dict]:
    """Return up to `limit` FAQ entries that share the most words with the question.

    A word in the entry's own question counts twice. This is matching, not understanding:
    the best match may still not answer what the customer asked.
    """
    asked = _words(question)
    scored = [(2 * len(asked & _words(e["q"])) + len(asked & _words(e["a"])), e) for e in FAQ]
    scored = [(s, e) for s, e in scored if s > 0]
    scored.sort(key=lambda se: se[0], reverse=True)
    return [dict(e) for _, e in scored[:limit]]
