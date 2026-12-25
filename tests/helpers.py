"""Run the bot (or any node) through ADK's real Runner, with in-memory services."""

from __future__ import annotations

from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService

from tests.fakes import user_message


async def run_once(node, text: str, user_id: str = "olivia", **runner_kwargs):
    """Send one message; return (events, final session)."""
    sessions = runner_kwargs.pop("session_service", None) or InMemorySessionService()
    # Like ADK Web, provide an artifact service unless the test brings its own.
    runner_kwargs.setdefault("artifact_service", InMemoryArtifactService())
    runner = Runner(
        app_name="wendlow_support", agent=node, session_service=sessions, **runner_kwargs
    )
    session = await sessions.create_session(app_name="wendlow_support", user_id=user_id)
    events = [
        e
        async for e in runner.run_async(
            user_id=user_id, session_id=session.id, new_message=user_message(text)
        )
    ]
    session = await sessions.get_session(
        app_name="wendlow_support", user_id=user_id, session_id=session.id
    )
    return events, session


def texts(events, author=None) -> list[str]:
    return [
        p.text
        for e in events
        if e.content and (author is None or e.author == author)
        for p in e.content.parts or []
        if p.text
    ]


async def run_app(app, parts, user_id: str = "olivia", **services):
    """Send one message made of several parts (text, files) through an App."""
    from google.genai import types

    sessions = services.pop("session_service", None) or InMemorySessionService()
    runner = Runner(app=app, session_service=sessions, **services)
    session = await sessions.create_session(app_name=app.name, user_id=user_id)
    message = types.Content(role="user", parts=parts)
    events = [
        e
        async for e in runner.run_async(user_id=user_id, session_id=session.id, new_message=message)
    ]
    session = await sessions.get_session(app_name=app.name, user_id=user_id, session_id=session.id)
    return events, session


async def run_chat(node, *messages, user_id: str = "olivia", **services):
    """Send several messages in one session; return (events of each turn, final session)."""
    sessions = InMemorySessionService()
    runner = Runner(app_name="wendlow_support", agent=node, session_service=sessions, **services)
    session = await sessions.create_session(app_name="wendlow_support", user_id=user_id)
    turns = []
    for message in messages:
        content = user_message(message) if isinstance(message, str) else message
        run = runner.run_async(user_id=user_id, session_id=session.id, new_message=content)
        turns.append([e async for e in run])
    session = await sessions.get_session(
        app_name="wendlow_support", user_id=user_id, session_id=session.id
    )
    return turns, session
