"""Chapter 11: the partial-return procedure moves into code, and the guard still sees it."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from services import payments
from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import refund_agent, returns_skills
from wendlow_support.callbacks import refund_amount, refund_limit_guard
from wendlow_support.tools import refund_partial_return

PARTIAL = SimpleNamespace(name="refund_partial_return")
ANANYA = SimpleNamespace(user_id="ananya", state={})
TWO_MUGS = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 2, "damaged": False}


def last_tool_result(events):
    return [fr.response for e in events for fr in e.get_function_responses()][-1]


def test_guard_works_out_the_amount_for_a_partial_return():
    assert refund_amount("refund_partial_return", TWO_MUGS, ANANYA) == Decimal("25.65")
    assert refund_limit_guard(PARTIAL, TWO_MUGS, ANANYA) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("quantity", ["lots", "2", 2.5, None, 0, 6])
async def test_a_quantity_that_makes_no_sense_pays_nothing_and_asks_nobody(quantity):
    args = {**TWO_MUGS, "quantity": quantity}
    assert refund_limit_guard(PARTIAL, args, ANANYA) is None  # nothing for a supervisor to see
    result = await refund_partial_return(**args, reason="changed mind", tool_context=ANANYA)
    assert result["status"] == "error"


def test_guard_blocks_a_large_partial_return():
    sofa = {"order_id": "WH-10452", "sku": "CALDER-SOFA-3", "quantity": 1, "damaged": True}
    ctx = SimpleNamespace(user_id="sofia", state={})
    assert refund_limit_guard(PARTIAL, sofa, ctx)["status"] == "blocked"
    assert ctx.state["pending_refund"]["amount"] == "2299.00"


@pytest.mark.asyncio
async def test_agent_refunds_two_mugs_without_naming_an_amount():
    before = len(payments.REFUNDS)
    model = ScriptedLlm(
        replies=[("refund_partial_return", {**TWO_MUGS, "reason": "changed mind"}), "Done."]
    )
    agent = refund_agent.model_copy(update={"model": model})
    events, _ = await run_once(agent, "Please refund two of my mugs", user_id="ananya")
    result = last_tool_result(events)
    assert result["status"] == "refunded" and result["quote"]["refund"] == "25.65"
    assert len(payments.REFUNDS) == before + 1


@pytest.mark.asyncio
async def test_skill_is_offered_through_the_skill_tools():
    names = {t.name for t in await returns_skills.get_tools(None)}
    assert {"load_skill", "load_skill_resource"} <= names


def test_refund_agent_thinks_before_acting():
    config = refund_agent.planner.thinking_config
    assert config.include_thoughts and config.thinking_level == "HIGH"
