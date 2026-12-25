"""Chapter 14: a supervisor is asked once for each refund, and decides the one they were shown."""

import pytest

from services import orders, payments
from tests.unit.test_approval import runner_with
from wendlow_support import client

SOFA = {"order_id": "WH-10452", "amount": "2299", "reason": "wrong item sent"}
DESK = {"order_id": "WH-20000", "amount": "800.00", "reason": "wrong item sent"}
YES = {"approved": True, "supervisor": "khushi"}


async def chat(replies, messages):
    client.APPROVALS.clear()
    runner = runner_with(replies)
    session = await runner.session_service.create_session(
        app_name="wendlow_support", user_id="sofia"
    )
    answers = [await client.ask(runner, "sofia", session.id, text) for text in messages]
    return runner, answers


@pytest.mark.asyncio
async def test_writing_again_does_not_ask_the_supervisor_twice():
    again = {**SOFA, "amount": "2299.00", "reason": "wrong item, please hurry"}
    replies = [("issue_refund", SOFA), "Passed on.", "Still waiting."]
    replies += [("issue_refund", again), "Already with the team."]
    runner, answers = await chat(replies, ["Refund my sofa", "Any news?", "Refund it now"])
    assert answers == [["Passed on."], ["Still waiting."], ["Already with the team."]]
    assert len(client.APPROVALS) == 1
    said = await client.decide(runner, client.APPROVALS.pop(), YES)
    assert "$2299.00 is approved" in said[0] and len(payments.REFUNDS) == 1


@pytest.mark.asyncio
async def test_each_decision_settles_the_refund_it_was_shown(monkeypatch):
    desk = {"sku": "DESK", "name": "Desk", "qty": 1, "price": "800.00"}
    monkeypatch.setitem(orders.ORDERS, "WH-20000", {**orders.ORDERS["WH-10452"], "items": [desk]})
    replies = [("issue_refund", DESK), "Passed on.", ("issue_refund", SOFA), "Passed on too."]
    runner, _ = await chat(replies, ["Refund my desk", "And my sofa"])
    first, second = client.APPROVALS
    assert "$800.00" in first["message"] and "$2299.00" in second["message"]
    assert "$800.00 is approved" in (await client.decide(runner, first, YES))[0]
    assert "$2299.00 is approved" in (await client.decide(runner, second, YES))[0]
    assert [r["order_id"] for r in payments.REFUNDS] == ["WH-20000", "WH-10452"]


@pytest.mark.asyncio
async def test_a_second_refund_stopped_in_one_message_is_not_lost_silently(monkeypatch):
    desk = {"sku": "DESK", "name": "Desk", "qty": 1, "price": "800.00"}
    monkeypatch.setitem(orders.ORDERS, "WH-20000", {**orders.ORDERS["WH-10452"], "items": [desk]})
    model = [("issue_refund", DESK), ("issue_refund", SOFA), "One passed on; send the other."]
    runner, _ = await chat([*model, ("issue_refund", SOFA), "Passed on."], ["Both", "The sofa"])
    assert ["$800.00" in client.APPROVALS[0]["message"], len(client.APPROVALS)] == [True, 2]
    for item in list(client.APPROVALS):
        await client.decide(runner, item, YES)
    assert [r["amount"] for r in payments.REFUNDS] == ["800.00", "2299.00"]
