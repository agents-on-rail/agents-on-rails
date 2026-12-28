"""Chapter 20: find the conversations an incident touched, and undo the bad replies."""

import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.adk import Runner
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.events import Event, get_active_events
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService
from google.genai import types

import services
from services import orders, payments
from tests.fakes import ScriptedLlm, user_message
from tests.unit.test_approval import YES, blocked_then_told, runner_with, sofia_asks
from wendlow_platform.guardrails import PAUSED_REPLY
from wendlow_platform.operations import find_affected, undo_turn
from wendlow_support import agents, client
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.policy import RETURN_WINDOW_DAYS
from wendlow_support.tools import issue_refund, quote_partial_return, refund_partial_return

APP = "wendlow_support"
WRONG = "You can return anything within 60 days."
SIXTY = r"60.{0,3}day"


def general_bot(*replies):
    model = ScriptedLlm(replies=list(replies), requests=[])
    agent = agents.general_agent.model_copy(update={"model": model})
    runner = Runner(
        app=App(name=APP, root_agent=agent),
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )
    return runner, model


async def talk(runner, user_id, *messages):
    """A new conversation with these messages. Returns its ID."""
    session = await runner.session_service.create_session(app_name=APP, user_id=user_id)
    for text in messages:
        await send(runner, user_id, session.id, text)
    return session.id


async def send(runner, user_id, session_id, text):
    who = {"user_id": user_id, "session_id": session_id}
    async for _ in runner.run_async(**who, new_message=user_message(text)):
        pass


async def events_of(runner, user_id, session_id):
    who = {"app_name": APP, "user_id": user_id, "session_id": session_id}
    return (await runner.session_service.get_session(**who)).events


def seen_by(model) -> str:
    """Everything in the last conversation the model was sent."""
    return " ".join(p.text or "" for c in model.requests[-1].contents for p in c.parts)


# --- Finding ---


@pytest.mark.asyncio
async def test_every_customer_and_every_conversation_is_searched():
    runner, _ = general_bot("Hello.", WRONG, WRONG, "Hello.", WRONG)
    ids = [
        ("ethan", await talk(runner, "ethan", "Hi", "Returns?")),
        ("ethan", await talk(runner, "ethan", "Returns?")),
    ]
    ids.append(("olivia", await talk(runner, "olivia", "Do I have 60 days?", "Returns?")))
    found = await find_affected(runner.session_service, APP, SIXTY)
    assert sorted((a.user_id, a.session_id) for a in found) == sorted(ids)
    assert {a.reply for a in found} == {WRONG}  # what Olivia wrote isn't a promise


@pytest.mark.parametrize(
    "parts,matches",
    [
        (["Our **60-day** window applies."], True),
        (["You have 60\nDAYS."], True),
        (["You have 60 ", "days."], True),  # one reply, in two parts
        (["You have 30 days."], False),
    ],
)
@pytest.mark.asyncio
async def test_the_ways_a_reply_can_be_written(parts, matches):
    sessions = InMemorySessionService()
    s = await sessions.create_session(app_name=APP, user_id="ethan")
    content = types.Content(role="model", parts=[types.Part(text=t) for t in parts])
    await sessions.append_event(s, Event(invocation_id="e-1", author="bot", content=content))
    assert bool(await find_affected(sessions, APP, SIXTY)) is matches


@pytest.mark.asyncio
async def test_what_the_customer_never_saw_is_not_a_reply():
    sessions = InMemorySessionService()
    s = await sessions.create_session(app_name=APP, user_id="ethan")
    thought = types.Part(text="The FAQ says 60 days, but the policy says 30.", thought=True)
    reply = types.Part(text="That order is outside our 30-day return window.")
    call = types.Part(function_call=types.FunctionCall(name="search_faq", args={}))
    on_the_way = types.Part(text="It may be 60 days: let me check.")
    for parts in ([thought, reply], [on_the_way, call]):
        content = types.Content(role="model", parts=parts)
        await sessions.append_event(s, Event(invocation_id="e-1", author="bot", content=content))
    assert await find_affected(sessions, APP, SIXTY) == []


@pytest.mark.asyncio
async def test_what_an_internal_agent_wrote_is_not_a_reply():
    sessions = InMemorySessionService()
    s = await sessions.create_session(app_name=APP, user_id="ethan")
    for author in ("classifier", "general_agent"):
        content = types.Content(role="model", parts=[types.Part(text='{"category": "general"}')])
        await sessions.append_event(s, Event(invocation_id=author, author=author, content=content))
    assert [a.invocation_id for a in await find_affected(sessions, APP, "general")] == [
        "general_agent"
    ]


@pytest.mark.asyncio
async def test_replies_before_the_incident_are_left_alone():
    runner, _ = general_bot(WRONG, WRONG)
    sid = await talk(runner, "ethan", "Returns?", "Sure?")
    first, second = [e for e in await events_of(runner, "ethan", sid) if e.author != "user"]
    found = await find_affected(runner.session_service, APP, SIXTY, since=second.timestamp)
    assert [a.invocation_id for a in found] == [second.invocation_id]
    assert await find_affected(runner.session_service, APP, SIXTY, second.timestamp + 1) == []


@pytest.mark.asyncio
async def test_a_conversation_deleted_during_the_search_does_not_stop_it():
    runner, _ = general_bot(WRONG, WRONG)
    gone = await talk(runner, "ethan", "Returns?")
    kept = await talk(runner, "olivia", "Returns?")
    sessions = runner.session_service
    listed = await sessions.list_sessions(app_name=APP)
    await sessions.delete_session(app_name=APP, user_id="ethan", session_id=gone)

    async def list_sessions(**_):
        return listed

    sessions.list_sessions = list_sessions
    assert [a.session_id for a in await find_affected(sessions, APP, SIXTY)] == [kept]


# --- Undoing ---


@pytest.mark.asyncio
async def test_the_bad_turn_and_every_later_one_go_and_the_history_stays():
    runner, model = general_bot("Hello.", WRONG, "9 to 5.", "Hi again.")
    sid = await talk(runner, "ethan", "Good morning", "Returns?", "Hours?")
    before = await events_of(runner, "ethan", sid)
    (item,) = await find_affected(runner.session_service, APP, SIXTY)
    assert await undo_turn(runner, item)

    after = await events_of(runner, "ethan", sid)
    assert after[: len(before)] == before  # nothing is deleted
    assert after[-1].actions.rewind_before_invocation_id == item.invocation_id
    await send(runner, "ethan", sid, "I'm back")
    seen = seen_by(model)
    assert "Hello." in seen and "60" not in seen and "9 to 5" not in seen


@pytest.mark.asyncio
async def test_two_bad_replies_undone_one_after_the_other_stay_undone():
    runner, model = general_bot(WRONG, "9 to 5.", "Yes, a 60-day window.", "Hello.", "Bye.")
    sid = await talk(runner, "ethan", "Returns?", "Hours?", "Sure?")
    found = await find_affected(runner.session_service, APP, SIXTY)
    assert [await undo_turn(runner, item) for item in found] == [True, False]
    assert await find_affected(runner.session_service, APP, SIXTY) == []
    await send(runner, "ethan", sid, "I'm back")
    assert "60" not in seen_by(model)
    assert not await undo_turn(runner, found[0])  # run by mistake later: "Hello." is safe
    await send(runner, "ethan", sid, "Thanks")
    assert "Hello." in seen_by(model)


@pytest.mark.parametrize("refile", [True, False])
@pytest.mark.asyncio
async def test_memory_forgets_the_promise_only_if_the_conversation_is_filed_again(refile):
    runner, _ = general_bot("Our window is here to help.", WRONG)
    sid = await talk(runner, "ethan", "Hi", "Returns?")
    sessions, memory = runner.session_service, runner.memory_service
    who = {"app_name": APP, "user_id": "ethan"}
    await memory.add_session_to_memory(await sessions.get_session(**who, session_id=sid))
    (item,) = await find_affected(sessions, APP, SIXTY)
    await undo_turn(runner, item, refile=refile)
    kept = str(await memory.search_memory(**who, query="window return days"))
    assert "here to help" in kept and ("60 days" in kept) is not refile


@pytest.mark.asyncio
async def test_undo_leaves_the_active_events_that_came_before():
    runner, _ = general_bot("One.", "Two.", WRONG)
    sid = await talk(runner, "ethan", "1", "2", "3")
    (item,) = await find_affected(runner.session_service, APP, SIXTY)
    await undo_turn(runner, item)
    active = get_active_events(await events_of(runner, "ethan", sid))
    told = [p.text for e in active if e.author != "user" and e.content for p in e.content.parts]
    assert told == ["One.", "Two."]


# --- The script for the person on call ---


@pytest.mark.asyncio
async def test_the_script_lists_first_and_undoes_only_what_you_name(monkeypatch, capsys):
    from deploy import affected as script

    runner, _ = general_bot(WRONG, WRONG)
    one = await talk(runner, "ethan", "Returns?")
    two = await talk(runner, "olivia", "Returns?")
    monkeypatch.setattr(script, "make_runner", lambda: runner)
    since = datetime(2026, 1, 1)
    await script.main(SIXTY, since, [])
    said = capsys.readouterr().out
    assert "2 replies in 2 conversations" in said and one in said and two in said
    assert len(await find_affected(runner.session_service, APP, SIXTY)) == 2
    await script.main(SIXTY, since, [one, "no-such-session"])
    said = capsys.readouterr().out
    assert f"{one}  undone" in said and "no-such-session  not undone" in said
    left = await find_affected(runner.session_service, APP, SIXTY)
    assert [item.session_id for item in left] == [two]


@pytest.mark.asyncio
async def test_the_script_keeps_to_the_time_you_give(monkeypatch, capsys):
    from deploy import affected as script

    runner, _ = general_bot(WRONG)
    await talk(runner, "ethan", "Returns?")
    monkeypatch.setattr(script, "make_runner", lambda: runner)
    await script.main(SIXTY, datetime(2099, 1, 1), [])
    assert "0 replies" in capsys.readouterr().out


@pytest.mark.parametrize("user_id,filed", [("ethan", True), ("a-visitor", False)])
@pytest.mark.asyncio
async def test_the_script_files_conversations_again_but_never_a_visitors(
    monkeypatch, user_id, filed
):
    """Visitors with no account would all share one memory (Chapter 8)."""
    from deploy import affected as script

    runner, _ = general_bot("Our window is here to help.", WRONG)
    sid = await talk(runner, user_id, "Hi", "Returns?")
    monkeypatch.setattr(script, "make_runner", lambda: runner)
    await script.main(SIXTY, datetime(2026, 1, 1), [sid])
    kept = await runner.memory_service.search_memory(app_name=APP, user_id=user_id, query="window")
    assert bool(kept.memories) is filed and "60 days" not in str(kept)


@pytest.mark.asyncio
async def test_the_script_leaves_a_refund_that_waits_for_a_supervisor(monkeypatch, capsys):
    from deploy import affected as script

    runner, _ = general_bot(WRONG)
    sid = await talk(runner, "ethan", "Returns?")
    monkeypatch.setattr(script, "make_runner", lambda: runner)
    monkeypatch.setattr(script, "waiting_requests", lambda session: [{"call_id": "1"}])
    await script.main(SIXTY, datetime(2026, 1, 1), [sid])
    assert "waiting for a supervisor" in capsys.readouterr().out
    assert len(await find_affected(runner.session_service, APP, SIXTY)) == 1


@pytest.mark.asyncio
async def test_a_conversation_deleted_after_the_search_does_not_stop_the_script(
    monkeypatch, capsys
):
    from deploy import affected as script

    runner, _ = general_bot(WRONG)
    sid = await talk(runner, "ethan", "Returns?")
    found = await find_affected(runner.session_service, APP, SIXTY)
    await runner.session_service.delete_session(app_name=APP, user_id="ethan", session_id=sid)
    assert not await undo_turn(runner, found[0])

    async def before_it_was_deleted(*args):
        return found

    monkeypatch.setattr(script, "make_runner", lambda: runner)
    monkeypatch.setattr(script, "find_affected", before_it_was_deleted)
    await script.main(SIXTY, datetime(2026, 1, 1), [sid])
    assert "the conversation was deleted" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_a_supervisors_answer_waits_until_the_pause_is_over(monkeypatch):
    """The runbook says so: settle waiting refunds after the bot resumes."""
    runner = runner_with(blocked_then_told())
    runner.plugin_manager.plugins[:] = client.app.plugins
    await sofia_asks(runner)
    item = client.APPROVALS[0]
    with monkeypatch.context() as patch:
        patch.setenv("WENDLOW_AGENTS_PAUSED", "1")
        assert await client.decide(runner, item, YES) == [PAUSED_REPLY]
    assert payments.REFUNDS == [] and client.APPROVALS == [item]
    assert "is approved (R-0001)" in (await client.decide(runner, item, YES))[0]


# --- The return window ---


def context(user_id, **state):
    session = SimpleNamespace(events=[])
    return SimpleNamespace(user_id=user_id, invocation_id="e-1", state=state, session=session)


@pytest.mark.parametrize(
    "days,status",
    [
        (0, "refunded"),
        (30, "refunded"),
        (31, "outside_window"),
        (45, "outside_window"),
        (-2, "outside_window"),  # still on its way
        (None, "outside_window"),
    ],
)
@pytest.mark.asyncio
async def test_return_window_is_enforced_in_code(monkeypatch, days, status):
    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", days)
    result = await issue_refund("WH-10388", "10.00", "wrong item sent", context("ethan"))
    assert result["status"] == status
    assert len(payments.REFUNDS) == (status == "refunded")


@pytest.mark.asyncio
async def test_a_late_change_of_mind_is_refused_too(monkeypatch):
    monkeypatch.setitem(orders.ORDERS["WH-10399"], "delivered_days_ago", 45)
    mugs = ("WH-10399", "PEBBLE-MUG", 2, False)
    assert quote_partial_return(*mugs, context("ananya"))["status"] == "outside_window"
    result = await refund_partial_return(*mugs, "changed mind", context("ananya"))
    assert result["status"] == "outside_window" and payments.REFUNDS == []


@pytest.mark.asyncio
async def test_a_late_return_says_so_even_when_a_supervisor_would_be_needed(monkeypatch):
    monkeypatch.setitem(orders.ORDERS["WH-10452"], "delivered_days_ago", 45)
    payments.send_refund("WH-10452", Decimal("600.00"), "earlier", "before")
    sofa = {"order_id": "WH-10452", "sku": "CALDER-SOFA-3", "quantity": 1, "damaged": True}
    call = ("refund_partial_return", {**sofa, "reason": "cracked leg"})
    runner = runner_with([call, "I'll pass it on."])
    session, _ = await sofia_asks(runner, photo=False)
    [result] = [
        r.response
        for e in await events_of(runner, "sofia", session.id)
        for r in e.get_function_responses()
    ]
    assert result["status"] == "outside_window"


def test_an_order_with_no_delivery_date_is_not_refunded(monkeypatch):
    order = {**orders.get_order("WH-10399"), "delivered_days_ago": None}
    monkeypatch.setattr(orders, "get_order_for", lambda user_id, order_id: order)
    quote = quote_partial_return("WH-10399", "PEBBLE-MUG", 2, False, context("ananya"))
    assert quote["status"] == "outside_window"


@pytest.mark.asyncio
async def test_a_late_customer_is_passed_on_not_told_it_is_over(monkeypatch):
    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", 45)
    result = await issue_refund("WH-10388", "89.00", "faulty", context("ethan"))
    message = result["message"]
    assert "faulty" in message and "don't say it's too late" in message
    assert "pass the request to the support team" in message


@pytest.mark.asyncio
async def test_a_supervisors_approval_is_not_undone_by_a_day_of_waiting(monkeypatch):
    """Asked on day 30 and approved on day 31: the supervisor has already decided."""
    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", 31)
    approved = context("ethan", **{"temp:approved_total": "89.00"})
    result = await issue_refund("WH-10388", "89.00", "wrong item sent", approved)
    assert result["status"] == "refunded"


@pytest.mark.asyncio
async def test_each_paid_refund_leaves_one_line_without_the_customers_words(monkeypatch, caplog):
    monkeypatch.setitem(orders.ORDERS["WH-10388"], "delivered_days_ago", 12)
    with caplog.at_level("INFO", logger="wendlow_support.tools"):
        await issue_refund("WH-10388", "89.00", "wrong item, says Ethan", context("ethan"))
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("refund:")]
    assert lines == ["refund: paid 89.00, delivered 12 days ago"]


def test_a_refund_stopped_for_a_supervisor_leaves_a_line_too(caplog):
    args = {"order_id": "WH-10452", "amount": "2299.00", "reason": "cracked leg"}
    with caplog.at_level("INFO", logger="wendlow_support.callbacks"):
        refund_limit_guard(SimpleNamespace(name="issue_refund"), args, context("sofia"))
    assert "refund: stopped, needs a supervisor" in caplog.text


def test_the_written_policy_gives_the_same_window():
    text = (Path(services.__file__).parent / "policy.md").read_text(encoding="utf-8")
    assert re.findall(r"within (\d+) days of delivery", text) == [str(RETURN_WINDOW_DAYS)]
