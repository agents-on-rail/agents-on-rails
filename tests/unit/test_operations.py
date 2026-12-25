"""Chapter 20: find the conversations an incident touched, and undo the bad replies."""

import pytest
from google.adk import Runner
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm, user_message
from wendlow_platform.operations import find_affected, undo_turn
from wendlow_support import agents

WRONG = "You can return anything within 60 days."


async def chat(runner, user_id, session_id, text):
    return [
        e
        async for e in runner.run_async(
            user_id=user_id, session_id=session_id, new_message=user_message(text)
        )
    ]


@pytest.mark.asyncio
async def test_find_and_undo_the_wrong_policy():
    model = ScriptedLlm(replies=[WRONG, "Our hours are 9 to 5."])
    agent = agents.general_agent.model_copy(update={"model": model})
    sessions = InMemorySessionService()
    runner = Runner(
        app=App(name="wendlow_support", root_agent=agent),
        session_service=sessions,
        artifact_service=InMemoryArtifactService(),
    )
    s = await sessions.create_session(app_name="wendlow_support", user_id="ethan")
    await chat(runner, "ethan", s.id, "How long do I have to return things?")
    await chat(runner, "ethan", s.id, "What are your hours?")

    affected = await find_affected(sessions, "wendlow_support", ["ethan", "olivia"], "60 days")
    assert [(a.user_id, a.reply) for a in affected] == [("ethan", WRONG)]

    await undo_turn(runner, affected[0])
    session = await sessions.get_session(
        app_name="wendlow_support", user_id="ethan", session_id=s.id
    )
    # History is kept for audit, but a rewind event now marks the bad turn as undone.
    assert any(e.actions.rewind_before_invocation_id for e in session.events)


@pytest.mark.parametrize("days,status", [(30, "refunded"), (45, "outside_window")])
@pytest.mark.asyncio
async def test_return_window_is_enforced_in_code(monkeypatch, days, status):
    from types import SimpleNamespace

    from services import orders
    from wendlow_support.tools import issue_refund

    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", days)
    session = SimpleNamespace(events=[])
    ctx = SimpleNamespace(user_id="ethan", invocation_id="e-1", state={}, session=session)
    result = await issue_refund("WH-10388", "10.00", "wrong item sent", ctx)
    assert result["status"] == status


def test_partial_quote_respects_the_window(monkeypatch):
    from types import SimpleNamespace

    from services import orders
    from wendlow_support.tools import quote_partial_return

    monkeypatch.setitem(orders.ORDERS["WH-10399"], "delivered_days_ago", 45)
    quote = quote_partial_return(
        "WH-10399", "PEBBLE-MUG", 2, False, SimpleNamespace(user_id="ananya")
    )
    assert quote["status"] == "outside_window"


@pytest.mark.asyncio
async def test_a_thought_that_mentions_the_phrase_is_not_a_reply():
    from google.adk.events import Event
    from google.genai import types

    sessions = InMemorySessionService()
    s = await sessions.create_session(app_name="wendlow_support", user_id="ethan")
    thought = types.Part(text="The FAQ says 60 days, but the policy says 30.", thought=True)
    reply = types.Part(text="That order is outside our 30-day return window.")
    event = Event(
        invocation_id="e-1",
        author="refund_agent",
        content=types.Content(role="model", parts=[thought, reply]),
    )
    await sessions.append_event(s, event)
    assert await find_affected(sessions, "wendlow_support", ["ethan"], "60 days") == []
