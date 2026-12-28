"""Chapter 12: when a model stays down, the customer still gets a reply and a ticket."""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from google.adk.models import FallbackModel

from services import payments, tickets
from tests.fakes import ScriptedLlm, UnavailableLlm
from tests.helpers import run_chat, run_once, texts
from tests.unit.test_routing import bot
from wendlow_support.tools import lookup_order

MUGS = {
    "order_id": "WH-10399",
    "sku": "PEBBLE-MUG",
    "quantity": 2,
    "damaged": False,
    "reason": "changed my mind",
}
SOFA = {
    "order_id": "WH-10452",
    "sku": "CALDER-SOFA-3",
    "quantity": 1,
    "damaged": False,
    "reason": "changed my mind",
}


class FailsAfterTheTool(UnavailableLlm):
    """Asks for a refund, and is down when it should write the reply."""

    args: dict
    times: int = 1  # how often it asks

    async def generate_content_async(self, llm_request, stream=False):
        if self.calls < self.times:
            self.calls += 1
            asks = ScriptedLlm(replies=[("refund_partial_return", self.args)])
            async for response in asks.generate_content_async(llm_request):
                yield response
            return
        async for response in super().generate_content_async(llm_request):
            yield response


def with_model(category, agent_name, model):
    workflow = bot(category)
    next(n for n in workflow.graph.nodes if n.name == agent_name).model = model
    return workflow


@pytest.mark.asyncio
@pytest.mark.parametrize("category", ["refund", "technical", "general"])
@pytest.mark.parametrize("status", [503, 400])
async def test_a_failed_model_still_means_a_reply_and_a_ticket(category, status):
    before = len(tickets.TICKETS)
    agent = f"{category}_agent"
    down = with_model(category, agent, UnavailableLlm(status=status))
    events, _ = await run_once(down, "Hello")
    assert "Please try again" in texts(events, agent)[-1]
    assert len(tickets.TICKETS) == before + 1


@pytest.mark.asyncio
async def test_a_refund_paid_before_the_failure_is_reported():
    down = with_model("refund", "refund_agent", FailsAfterTheTool(args=MUGS))
    events, _ = await run_once(down, "Yes, please refund the two mugs", user_id="ananya")
    reply = texts(events, "refund_agent")[-1]
    assert [r["amount"] for r in payments.REFUNDS] == ["25.65"]
    assert "$25.65 (R-0001) is issued" in reply and "try again" not in reply


@pytest.mark.asyncio
async def test_a_refund_asked_for_twice_is_named_once():
    down = with_model("refund", "refund_agent", FailsAfterTheTool(args=MUGS, times=2))
    events, _ = await run_once(down, "Yes, please refund the two mugs", user_id="ananya")
    assert len(payments.REFUNDS) == 1
    assert texts(events, "refund_agent")[-1].count("R-0001") == 1


@pytest.mark.asyncio
async def test_a_refund_the_guard_stopped_is_with_the_team():
    down = with_model("refund", "refund_agent", FailsAfterTheTool(args=SOFA))
    events, _ = await run_once(down, "Please refund my sofa", user_id="sofia")
    reply = texts(events, "refund_agent")[-1]
    assert not payments.REFUNDS
    assert "passed to our team" in reply and "try again" not in reply


@pytest.mark.asyncio
async def test_an_earlier_refund_is_not_repeated():
    paid = ("refund_partial_return", MUGS)
    down = UnavailableLlm()
    workflow = bot("refund", "technical", refund_agent=[paid, "Refunded."])
    next(n for n in workflow.graph.nodes if n.name == "technical_agent").model = down
    turns, _ = await run_chat(workflow, "Refund two", "The app is down", user_id="ananya")
    assert payments.REFUNDS and down.calls == 1
    assert "R-0001" not in texts(turns[1], "technical_agent")[-1]


@pytest.mark.asyncio
async def test_when_the_classifier_is_down_the_general_agent_answers():
    down = FallbackModel(models=[UnavailableLlm(), UnavailableLlm()])
    events, _ = await run_once(with_model("refund", "classifier", down), "Hello")
    assert texts(events, "general_agent") == ["general reply"]


def test_a_new_conversation_sees_refunds_already_issued():
    payments.send_refund("WH-10399", Decimal("25.65"), "changed my mind", "run-1", sku="PEBBLE-MUG")
    order = lookup_order("wh-10399", SimpleNamespace(user_id="ananya", state={}))
    assert [(r["refund_id"], r["amount"]) for r in order["refunds"]] == [("R-0001", "25.65")]
    assert "request_id" not in order["refunds"][0]
