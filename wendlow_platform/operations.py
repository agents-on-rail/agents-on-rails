"""Tools for the people running agents: find affected conversations, undo bad turns (Ch 20)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from google.adk import Runner
from google.adk.events import Event, get_active_events
from google.adk.sessions import BaseSessionService

from .guardrails import INTERNAL_AGENTS


@dataclass(frozen=True)
class Affected:
    user_id: str
    session_id: str
    invocation_id: str  # the request whose reply matched the pattern
    reply: str


def shown_text(event: Event) -> str:
    """What the customer read in one event: no thoughts, and nothing said on the way."""
    if event.author == "user" or not event.content or not event.is_final_response():
        return ""
    parts = [p.text for p in event.content.parts or [] if p.text and not p.thought]
    return " ".join(" ".join(parts).split())  # a line break counts as a space


# [start:find-affected]
async def find_affected(
    sessions: BaseSessionService,
    app_name: str,
    pattern: str,
    since: float = 0,  # in seconds since 1970, as events count time
    internal: frozenset[str] = INTERNAL_AGENTS,  # customers don't read these
) -> list[Affected]:
    """Every reply since a time, in any conversation, that matches a pattern."""
    found = []
    everyone = await sessions.list_sessions(app_name=app_name)
    for one in everyone.sessions:
        if one.last_update_time < since:
            continue  # a quiet conversation: don't open it
        who = {"user_id": one.user_id, "session_id": one.id}
        session = await sessions.get_session(app_name=app_name, **who)
        # Turns that were already undone are left out.
        for event in get_active_events(session.events) if session else []:
            text = shown_text(event)
            if event.timestamp < since or event.author in internal:
                continue
            if not re.search(pattern, text, re.I):
                continue
            run_id = event.invocation_id
            found.append(Affected(**who, invocation_id=run_id, reply=text))
    return found


# [end:find-affected]


# [start:undo-turn]
async def undo_turn(runner: Runner, item: Affected, refile: bool = False) -> bool:
    """Rewind a session to before the request that got a bad reply.

    Every later turn goes too. State and artifacts go back. User and app state
    don't, and nothing outside ADK is undone: a refund that was paid stays paid.
    """
    who = {"user_id": item.user_id, "session_id": item.session_id}
    sessions, app = runner.session_service, runner.app_name
    session = await sessions.get_session(app_name=app, **who)
    events = get_active_events(session.events) if session else []
    run_id = item.invocation_id
    if run_id not in {event.invocation_id for event in events}:
        return False  # deleted or undone: a second rewind would bring turns back
    await runner.rewind_async(**who, rewind_before_invocation_id=run_id)
    if refile:  # file it in memory again, without the turns that are gone
        session = await sessions.get_session(app_name=app, **who)
        await runner.memory_service.add_session_to_memory(session)
    return True


# [end:undo-turn]
