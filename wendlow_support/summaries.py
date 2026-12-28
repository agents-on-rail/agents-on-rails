"""Summaries of long conversations: no card numbers, a time limit, and never an empty one."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.events import Event

from .callbacks import CARD

log = logging.getLogger(__name__)
APPROVAL = "adk_request_input"  # the name ADK gives to both
SUMMARY_SECONDS = 15  # the customer's reply waits for the summary


def without_approvals(event: Event) -> Event:
    """A supervisor's question and answer are left out: the note is for the team (Chapter 14)."""
    for part in (event.content and event.content.parts) or []:
        if part.function_call and part.function_call.name == APPROVAL:
            part.function_call = None
        if part.function_response and part.function_response.name == APPROVAL:
            part.function_response = None
    return event


# [start:safe-summarizer]
def masked(value: Any) -> Any:
    """The same data, with every card number in it masked."""
    if isinstance(value, dict):
        return {k: masked(v) for k, v in value.items()}
    if isinstance(value, list):
        return [masked(v) for v in value]
    if CARD.search(str(value)):  # in text, or as a whole number
        return CARD.sub(r"[card ending \1]", str(value))
    return value


class SafeSummarizer(LlmEventSummarizer):
    """ADK's summarizer, made safe. None means: keep the full history."""

    async def maybe_summarize_events(
        self,
        *,
        events: list[Event],
    ) -> Event | None:
        try:
            copies = [masked(json.loads(e.model_dump_json())) for e in events]
            safe = [Event.model_validate_json(json.dumps(c)) for c in copies]
            safe = [without_approvals(event) for event in safe]
            writing = super().maybe_summarize_events(events=safe)
            summary = await asyncio.wait_for(writing, SUMMARY_SECONDS)
        except Exception as problem:  # too slow, or the model is down
            log.warning("no summary this time: %r", problem)
            return None
        content = summary and summary.actions.compaction.compacted_content
        parts = (content and content.parts) or []
        if not any((p.text or "").strip() for p in parts if not p.thought):
            return None  # an empty summary would erase the conversation
        return summary


# [end:safe-summarizer]
