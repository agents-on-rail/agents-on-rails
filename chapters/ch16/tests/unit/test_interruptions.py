"""Chapter 13: runs that are stopped, cut off or fail, and two messages at once."""

import asyncio

import pytest
from google.adk import Runner
from google.adk.apps import App
from google.adk.apps.app import ResumabilityConfig
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from services import payments, tickets
from tests.unit.test_routing import bot
from wendlow_support.client import ask, resume

NAME = "wendlow_support"
MUG = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 1, "damaged": False}
RETURN_MUG = ("refund_partial_return", {**MUG, "reason": "changed my mind"})
CUSHIONS = {"order_id": "WH-10452", "amount": "300.00", "reason": "missing part: cushions"}
LOOK_UP = ("lookup_order", {"order_id": "WH-10399"})


class Shutdown(BaseException):
    """The program ends here, as in a deployment: nothing after this line runs."""


def runner_on(sessions, *categories, **replies) -> Runner:
    """A new Runner, as after a restart. Only what is in `sessions` has survived."""
    app = App(
        name=NAME,
        root_agent=bot(*categories, **replies),
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    artifacts = InMemoryArtifactService()
    return Runner(app=app, session_service=sessions, artifact_service=artifacts)


def refund_agent(runner):
    return next(n for n in runner.app.root_agent.graph.nodes if n.name == "refund_agent")


def tickets_since(before: int) -> list[dict]:
    return tickets.TICKETS[before:]


async def last_run(sessions, user_id, session_id) -> str:
    session = await sessions.get_session(app_name=NAME, user_id=user_id, session_id=session_id)
    return session.events[-1].invocation_id


async def cut_off_while_paying(path, monkeypatch, user_id, call, before=False) -> str:
    """Pay a refund and end the program before its result is saved. Return the session ID."""
    sessions = SqliteSessionService(str(path))
    session = await sessions.create_session(app_name=NAME, user_id=user_id)
    runner = runner_on(sessions, "refund", refund_agent=[call])
    pay = payments.send_refund

    def pay_and_stop(*args, **kwargs):
        if not before:
            pay(*args, **kwargs)
        raise Shutdown

    with monkeypatch.context() as patch:
        patch.setattr(payments, "send_refund", pay_and_stop)
        with pytest.raises(BaseException):  # noqa: B017 - the stand-in for a crash
            await ask(runner, user_id, session.id, "Please refund me")
    return session.id


@pytest.fixture(autouse=True)
def no_refunds_yet(monkeypatch):
    monkeypatch.setattr(payments, "REFUNDS", [])


@pytest.mark.asyncio
@pytest.mark.parametrize("before", [True, False])
async def test_a_refund_cut_off_and_resumed_is_paid_once(tmp_path, monkeypatch, before):
    path, count = tmp_path / "sessions.db", len(tickets.TICKETS)
    session_id = await cut_off_while_paying(path, monkeypatch, "ananya", RETURN_MUG, before)
    assert len(payments.REFUNDS) == (0 if before else 1)

    sessions = SqliteSessionService(str(path))  # the program starts again
    runner = runner_on(sessions, refund_agent=["Your refund is issued."])
    run = await last_run(sessions, "ananya", session_id)
    assert await resume(runner, "ananya", session_id, run) == ["Your refund is issued."]
    assert [r["amount"] for r in payments.REFUNDS] == ["12.82"]
    assert len(tickets_since(count)) == 1


@pytest.mark.asyncio
async def test_a_paid_refund_does_not_count_against_itself(tmp_path, monkeypatch):
    call = ("issue_refund", CUSHIONS)
    session_id = await cut_off_while_paying(tmp_path / "s.db", monkeypatch, "sofia", call)
    sessions = SqliteSessionService(str(tmp_path / "s.db"))
    runner = runner_on(sessions, refund_agent=["Issued."])
    run = await last_run(sessions, "sofia", session_id)
    assert await resume(runner, "sofia", session_id, run) == ["Issued."]
    session = await sessions.get_session(app_name=NAME, user_id="sofia", session_id=session_id)
    assert not session.state.get("pending_refund") and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_asking_again_after_a_stop_does_not_pay_twice():
    sessions, stop = InMemorySessionService(), asyncio.Event()
    script = [RETURN_MUG, RETURN_MUG, "Done.", RETURN_MUG, "And that one."]
    runner = runner_on(sessions, "refund", "refund", "refund", refund_agent=script)
    session = await sessions.create_session(app_name=NAME, user_id="ananya")
    agent = refund_agent(runner)
    usual = agent.after_tool_callback

    async def customer_leaves(*args, **kwargs):  # paid, but the result is not saved yet
        stop.set()
        await asyncio.sleep(1)

    agent.after_tool_callback = customer_leaves
    assert await ask(runner, "ananya", session.id, "One mug back, please", stop=stop) == []
    agent.after_tool_callback = usual
    assert await ask(runner, "ananya", session.id, "Did that work?") == ["Done."]
    assert len(payments.REFUNDS) == 1  # the same refund, found again
    assert await ask(runner, "ananya", session.id, "Now another mug") == ["And that one."]
    assert len(payments.REFUNDS) == 2  # a new wish is a new refund


@pytest.mark.asyncio
async def test_a_runaway_still_gets_an_answer_and_a_ticket(caplog):
    sessions, count = InMemorySessionService(), len(tickets.TICKETS)
    runner = runner_on(sessions, "refund", refund_agent=[RETURN_MUG, *[LOOK_UP] * 30])
    session = await sessions.create_session(app_name=NAME, user_id="ananya")
    [reply] = await ask(runner, "ananya", session.id, "One mug back, please")
    assert "$12.82 (R-0001) is issued" in reply and "no need to ask again" in reply
    assert "limit of `20` exceeded" in caplog.text  # the reason is in the log
    [ticket] = tickets_since(count)
    assert ticket["request"] == "One mug back, please" and ticket["customer"] == "Ananya Iyer"
    session = await sessions.get_session(app_name=NAME, user_id="ananya", session_id=session.id)
    assert session.state["user:open_tickets"] == [ticket["ticket_id"]]


@pytest.mark.asyncio
async def test_a_tool_that_fails_still_gets_an_answer_and_a_ticket(monkeypatch):
    def down(*args, **kwargs):
        raise ConnectionError("payments are down")

    monkeypatch.setattr(payments, "send_refund", down)
    sessions, count = InMemorySessionService(), len(tickets.TICKETS)
    runner = runner_on(sessions, "refund", refund_agent=[RETURN_MUG])
    session = await sessions.create_session(app_name=NAME, user_id="ananya")
    [reply] = await ask(runner, "ananya", session.id, "One mug back, please")
    assert "try again in a few minutes" in reply and len(tickets_since(count)) == 1


@pytest.mark.asyncio
async def test_somebody_elses_session_is_refused():
    sessions = InMemorySessionService()
    runner = runner_on(sessions, "general")
    session = await sessions.create_session(app_name=NAME, user_id="olivia")
    with pytest.raises(Exception, match="(?i)not found"):
        await ask(runner, "ethan", session.id, "Let me in")


@pytest.mark.asyncio
@pytest.mark.parametrize("mistake", ["customer", "conversation", "run"])
async def test_only_a_run_of_this_customers_conversation_can_be_resumed(mistake):
    sessions = InMemorySessionService()
    runner = runner_on(sessions, "general", general_agent=["Hello."])
    session = await sessions.create_session(app_name=NAME, user_id="olivia")
    await ask(runner, "olivia", session.id, "Hi")
    right = {
        "customer": "olivia",
        "conversation": session.id,
        "run": await last_run(sessions, "olivia", session.id),
    }
    count = len(tickets.TICKETS)
    with pytest.raises(LookupError, match="no such"):
        await resume(runner, *{**right, mistake: "ethan"}.values())
    assert tickets_since(count) == []


@pytest.mark.asyncio
async def test_two_messages_at_once_are_answered_one_after_the_other(tmp_path):
    sessions, count = SqliteSessionService(str(tmp_path / "s.db")), len(tickets.TICKETS)
    runner = runner_on(sessions, "general", "general", general_agent=["One.", "Two."])
    session = await sessions.create_session(app_name=NAME, user_id="olivia")
    messages = [ask(runner, "olivia", session.id, text) for text in ("First", "Second")]
    assert await asyncio.gather(*messages) == [["One."], ["Two."]]
    assert len(tickets_since(count)) == 2


@pytest.mark.asyncio
async def test_a_run_cut_off_while_logging_its_ticket_logs_it_once(monkeypatch):
    sessions, count = InMemorySessionService(), len(tickets.TICKETS)
    session = await sessions.create_session(app_name=NAME, user_id="olivia")
    runner = runner_on(sessions, "general", general_agent=["Hello."])

    async def end_here(ctx, ticket):
        raise ConnectionError("the storage is down")

    with monkeypatch.context() as patch:
        patch.setattr("wendlow_support.nodes.save_ticket_copy", end_here)
        assert await ask(runner, "olivia", session.id, "Hi") == ["Hello."]
    assert len(tickets_since(count)) == 1


def test_the_chat_ends_quietly_on_ctrl_d(monkeypatch):
    from wendlow_support import client

    def ctrl_d(prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", ctrl_d)
    assert client._typed() == "quit"
