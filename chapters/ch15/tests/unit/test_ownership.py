"""Chapter 7: someone else's order is out of reach, whichever tool is asked."""

import inspect
from types import SimpleNamespace

import pytest
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from services import customers, payments, tickets
from tests.helpers import run_once
from tests.unit.test_state import scripted_bot
from wendlow_support.callbacks import refund_limit_guard
from wendlow_support.tools import issue_refund, lookup_order


def signed_in(user_id, run="e-1"):
    session = SimpleNamespace(events=[])
    return SimpleNamespace(user_id=user_id, invocation_id=run, state={}, session=session)


async def refund(order_id, amount, context):
    """What a model gets back: the guard's answer, or else the tool's."""
    args = {"order_id": order_id, "amount": amount, "reason": "wrong item sent"}
    result = refund_limit_guard(SimpleNamespace(name="issue_refund"), args, context)
    result = result or issue_refund(**args, tool_context=context)
    return await result if inspect.isawaitable(result) else result


def test_someone_elses_order_looks_like_no_order():
    theirs = lookup_order("WH-10452", signed_in("olivia"))
    missing = lookup_order("WH-99999", signed_in("olivia"))
    assert str(theirs).replace("WH-10452", "WH-99999") == str(missing)


@pytest.mark.parametrize("amount", ["89.00", "499.00", "500.01", "0", "NaN", "lots"])
@pytest.mark.asyncio
async def test_someone_elses_order_cannot_be_refunded_or_probed(amount):
    before = len(payments.REFUNDS)
    olivia, again = signed_in("olivia"), signed_in("olivia")
    theirs = await refund("WH-10388", amount, olivia)  # Ethan's
    missing = await refund("WH-99999", amount, again)
    assert theirs["status"] == "error" and len(payments.REFUNDS) == before
    assert str(theirs).replace("WH-10388", "WH-99999") == str(missing)
    assert olivia.state == again.state == {}


@pytest.mark.asyncio
async def test_an_earlier_refund_on_someone_elses_order_does_not_show():
    assert (await refund("WH-10452", "450.00", signed_in("sofia")))["status"] == "refunded"
    olivia = signed_in("olivia", "e-2")
    assert (await refund("WH-10452", "100.00", olivia))["status"] == "error"
    assert "pending_refund" not in olivia.state


@pytest.mark.asyncio
async def test_two_customers_with_the_same_name_are_two_customers(monkeypatch):
    twin = {"name": "Olivia Bennett", "region": "US"}
    monkeypatch.setitem(customers.ACCOUNTS, "olivia2", twin)
    assert lookup_order("WH-10417", signed_in("olivia2"))["status"] == "not_found"
    assert (await refund("WH-10417", "1.00", signed_in("olivia2")))["status"] == "error"
    _, session = await run_once(scripted_bot(1), "About WH-10417", user_id="olivia2")
    assert session.state["order_id"] is None


def test_a_customer_who_changes_name_keeps_their_orders(monkeypatch):
    monkeypatch.setitem(customers.ACCOUNTS, "olivia", {"name": "Olivia Carter", "region": "UK"})
    assert lookup_order("WH-10417", signed_in("olivia"))["status"] == "found"


@pytest.mark.asyncio
async def test_a_deleted_account_leaves_no_name_behind(monkeypatch):
    sessions = InMemorySessionService()
    await run_once(scripted_bot(1), "Hello", session_service=sessions)
    monkeypatch.delitem(customers.ACCOUNTS, "olivia")
    _, session = await run_once(scripted_bot(1), "Hello", session_service=sessions)
    assert session.state["user:customer_name"] is None


@pytest.mark.asyncio
async def test_the_customers_own_order_is_found_among_others():
    _, session = await run_once(scripted_bot(1), "Not WH-10452, mine is wh-10417")
    assert session.state["order_id"] == "WH-10417"


@pytest.mark.asyncio
async def test_the_next_conversation_knows_the_open_ticket(tmp_path, monkeypatch):
    sessions = SqliteSessionService(db_path=str(tmp_path / "sessions.db"))
    bot = scripted_bot(2)
    monkeypatch.setattr(tickets, "_last_number", 0)
    _, first = await run_once(bot, "Hello", session_service=sessions)
    monkeypatch.setattr(tickets, "_last_number", 0)  # the program restarts
    _, second = await run_once(bot, "Any open tickets?", session_service=sessions)
    agent = next(node for node in bot.graph.nodes if node.name == "general_agent")
    ticket = first.state["last_ticket"]
    assert ticket in agent.model.requests[-1].config.system_instruction
    assert second.state["last_ticket"] != ticket
    assert second.state["user:region"] == "UK"
