"""Tools for the people running agents: find affected conversations, undo bad turns (Ch 20)."""

from __future__ import annotations

from dataclasses import dataclass

from google.adk import Runner
from google.adk.sessions import BaseSessionService


@dataclass(frozen=True)
class Affected:
    user_id: str
    session_id: str
    invocation_id: str  # the request whose reply contained the phrase
    reply: str


# [start:find-affected]
async def find_affected(
    sessions: BaseSessionService, app_name: str, user_ids: list[str], phrase: str
) -> list[Affected]:
    """Every reply in these customers' sessions that contains a phrase, such as a wrong policy."""
    found = []
    for user_id in user_ids:
        listing = await sessions.list_sessions(app_name=app_name, user_id=user_id)
        for summary in listing.sessions:
            session = await sessions.get_session(
                app_name=app_name, user_id=user_id, session_id=summary.id
            )
            for event in session.events:
                if event.author == "user" or not event.content:
                    continue
                # Only what the customer saw: thought summaries are never shown to them.
                text = " ".join(
                    p.text for p in event.content.parts or [] if p.text and not p.thought
                )
                if phrase.lower() in text.lower():
                    found.append(Affected(user_id, session.id, event.invocation_id, text))
    return found


# [end:find-affected]


# [start:undo-turn]
async def undo_turn(runner: Runner, item: Affected) -> None:
    """Rewind one session to before the bad reply, so the agent no longer builds on it.

    Session state and artifacts go back; user and app state do not, and nothing outside
    ADK is undone: a refund that was paid stays paid.
    """
    await runner.rewind_async(
        user_id=item.user_id,
        session_id=item.session_id,
        rewind_before_invocation_id=item.invocation_id,
    )


# [end:undo-turn]
