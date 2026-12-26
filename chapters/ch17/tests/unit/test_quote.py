"""Chapter 10: partial returns are quoted exactly, in code."""

from types import SimpleNamespace

import pytest

from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import calculator, refund_agent
from wendlow_support.tools import quote_partial_return

ANANYA = SimpleNamespace(user_id="ananya")


def test_ananyas_two_mugs():
    quote = quote_partial_return("WH-10399", "PEBBLE-MUG", 2, False, ANANYA)
    assert quote == {
        "status": "quoted",
        "unit_price_paid": "13.50",
        "goods": "27.00",
        "restocking_fee": "1.35",
        "refund": "25.65",
    }


def test_damaged_items_have_no_fee():
    quote = quote_partial_return("WH-10399", "PEBBLE-MUG", 2, True, ANANYA)
    assert quote["restocking_fee"] == "0.00" and quote["refund"] == "27.00"


@pytest.mark.parametrize("qty", [0, 6, -1])
def test_impossible_quantities_are_refused(qty):
    assert quote_partial_return("WH-10399", "PEBBLE-MUG", qty, False, ANANYA)["status"] == "error"


def test_half_a_cent_is_rounded_up():
    quote = quote_partial_return("WH-10399", "PEBBLE-MUG", 3, False, ANANYA)
    assert quote["restocking_fee"] == "2.03" and quote["refund"] == "38.47"  # from 2.025


@pytest.mark.parametrize("qty, damaged", [("2", False), (2.5, False), (True, False), (2, "false")])
def test_values_of_the_wrong_type_are_refused(qty, damaged):
    assert quote_partial_return("WH-10399", "PEBBLE-MUG", qty, damaged, ANANYA)["status"] == "error"


def test_an_item_code_is_tidied():
    assert quote_partial_return("WH-10399", " pebble-mug ", 2, False, ANANYA)["refund"] == "25.65"


def test_only_the_customers_own_orders():
    olivia = SimpleNamespace(user_id="olivia")
    assert quote_partial_return("WH-10399", "PEBBLE-MUG", 2, False, olivia)["status"] == "error"


def test_calculator_runs_code_and_is_offered_as_a_tool():
    assert calculator.code_executor is not None
    assert "calculator" in [getattr(t, "name", None) for t in refund_agent.tools]


@pytest.mark.asyncio
async def test_refund_agent_uses_the_quote():
    call = (
        "quote_partial_return",
        {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 2, "damaged": False},
    )
    agent = refund_agent.model_copy(
        update={"model": ScriptedLlm(replies=[call, "You'll get $25.65 back."])}
    )
    events, _ = await run_once(agent, "I want to return two mugs", user_id="ananya")
    results = [fr.response for e in events for fr in e.get_function_responses()]
    assert results[0]["refund"] == "25.65"
