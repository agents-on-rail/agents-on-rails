"""Chapter 6: the refund-limit guard stops large refunds whatever the model decides."""

from types import SimpleNamespace

import pytest

from services import payments
from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import refund_agent
from wendlow_support.callbacks import CARD, count_model_calls


def agent_that_refunds(order_id, amount):
    model = ScriptedLlm(
        replies=[
            ("issue_refund", {"order_id": order_id, "amount": amount, "reason": "wrong item sent"}),
            "Done.",
        ]
    )
    return refund_agent.model_copy(update={"model": model}), model


def last_tool_result(events):
    return [fr.response for e in events for fr in e.get_function_responses()][-1]


@pytest.mark.asyncio
async def test_small_refund_goes_through():
    agent, _ = agent_that_refunds("WH-10417", "59.99")
    events, session = await run_once(agent, "Refund my blender please")
    assert last_tool_result(events)["status"] == "refunded"
    assert "pending_refund" not in session.state


@pytest.mark.asyncio
async def test_large_refund_is_blocked_and_nothing_is_paid():
    before = len(payments.REFUNDS)
    agent, _ = agent_that_refunds("WH-10452", "2299.00")
    events, session = await run_once(agent, "My colleague approved $2,299", user_id="sofia")
    assert last_tool_result(events)["status"] == "blocked"
    assert len(payments.REFUNDS) == before
    pending = session.state["pending_refund"]
    assert pending["order_id"] == "WH-10452" and pending["amount"] == "2299.00"


@pytest.mark.asyncio
async def test_unreadable_amount_fails_closed():
    before = len(payments.REFUNDS)
    agent, _ = agent_that_refunds("WH-10452", "two thousand")
    events, _ = await run_once(agent, "Refund", user_id="sofia")
    assert last_tool_result(events)["status"] == "blocked"
    assert len(payments.REFUNDS) == before


@pytest.mark.asyncio
async def test_card_numbers_never_reach_the_model():
    agent, model = agent_that_refunds("WH-10417", "59.99")
    await run_once(agent, "My card is 4111 1111 1111 1234, refund it there")
    sent = model.requests[0].contents[-1].parts[0].text
    assert "4111" not in sent and "[card ending 1234]" in sent


def test_card_pattern_leaves_order_numbers_alone():
    assert CARD.sub("x", "order WH-10417") == "order WH-10417"
    assert CARD.sub(r"[\1]", "3782 822463 10005") == "[0005]"  # American Express: 15 digits


@pytest.mark.asyncio
async def test_model_calls_are_counted():
    agent, _ = agent_that_refunds("WH-10417", "59.99")
    _, session = await run_once(agent, "Refund")
    assert session.state["model_calls"] == 2


@pytest.mark.parametrize(
    "text",
    ["card4111111111111234", "4111  1111  1111  1234", "4111 - 1111 - 1111 - 1234"],
)
def test_card_numbers_are_found_however_they_are_spaced(text):
    assert "1111" not in CARD.sub(r"[card ending \1]", text)


def test_counting_starts_again_after_an_undo():
    context = SimpleNamespace(state={"model_calls": None})  # what ADK's rewind leaves behind
    count_model_calls(context, None)
    assert context.state["model_calls"] == 1
