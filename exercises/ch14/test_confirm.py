import pytest

from exercises.ch14.confirm import needs_confirmation, refund_agent_with_confirmation
from services import payments
from tests.fakes import ScriptedLlm
from tests.helpers import run_once


def agent(amount, order_id="WH-10388"):
    call = ("issue_refund", {"order_id": order_id, "amount": amount, "reason": "wrong item sent"})
    model = ScriptedLlm(replies=[call, "Please confirm the refund."])
    return refund_agent_with_confirmation.model_copy(update={"model": model})


def confirmation_requests(events):
    return [
        c for e in events for c in e.get_function_calls() if c.name == "adk_request_confirmation"
    ]


@pytest.mark.asyncio
async def test_refund_under_100_needs_no_confirmation():
    before = len(payments.REFUNDS)
    events, _ = await run_once(agent("89.00"), "Refund my kettle", user_id="ethan")
    assert confirmation_requests(events) == []  # $89.00: no confirmation needed
    assert len(payments.REFUNDS) == before + 1


@pytest.mark.asyncio
async def test_refund_of_450_asks_first():
    # Under the $500 supervisor limit, so the guard lets it through to the confirmation.
    before = len(payments.REFUNDS)
    events, _ = await run_once(agent("450.00", "WH-10452"), "Part refund", user_id="sofia")
    assert len(confirmation_requests(events)) == 1
    assert len(payments.REFUNDS) == before


@pytest.mark.parametrize("amount, asks", [("100.00", False), ("100.01", True), (None, True)])
def test_an_amount_that_cannot_be_read_asks_too(amount, asks):
    assert needs_confirmation("WH-10388", amount, "wrong item", None) is asks
