import pytest

from exercises.ch06.callbacks import record_refund, refund_guard_with_window
from services import orders
from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import refund_agent


def agent(order_id, amount):
    model = ScriptedLlm(
        replies=[
            ("issue_refund", {"order_id": order_id, "amount": amount, "reason": "wrong item"}),
            "ok",
        ]
    )
    return refund_agent.model_copy(
        update={
            "model": model,
            "after_tool_callback": record_refund,
            "before_tool_callback": refund_guard_with_window,
        }
    )


@pytest.mark.asyncio
async def test_refunds_are_recorded():
    _, session = await run_once(agent("WH-10417", "59.99"), "refund")
    assert session.state["refunds_issued"][0]["amount"] == "59.99"


@pytest.mark.asyncio
async def test_old_orders_are_refused(monkeypatch):
    monkeypatch.setitem(orders.ORDERS["WH-10417"], "delivered_days_ago", 45)
    events, session = await run_once(agent("WH-10417", "59.99"), "refund")
    result = [fr.response for e in events for fr in e.get_function_responses()][-1]
    assert result["status"] == "blocked"
    assert "refunds_issued" not in session.state


@pytest.mark.asyncio
async def test_unknown_orders_are_refused():
    events, session = await run_once(agent("WH-99999", "59.99"), "refund")
    result = [fr.response for e in events for fr in e.get_function_responses()][-1]
    assert result == {"status": "blocked", "message": "There is no order WH-99999."}
    assert "refunds_issued" not in session.state


@pytest.mark.asyncio
async def test_the_same_refund_twice_is_listed_once():
    call = ("issue_refund", {"order_id": "WH-10417", "amount": "20.00", "reason": "wrong item"})
    refunds = agent("WH-10417", "20.00")
    refunds.model = ScriptedLlm(replies=[call, call, "ok"])
    _, session = await run_once(refunds, "refund")
    assert len(session.state["refunds_issued"]) == 1
