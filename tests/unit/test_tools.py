"""Chapter 3: the tools return Wendlow Home's facts, and the agent uses them."""

from types import SimpleNamespace

import pytest
from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm, user_message
from wendlow_support.agents import refund_agent as root_agent
from wendlow_support.tools import get_refund_policy, lookup_order, search_faq


def as_user(user_id):
    """A stand-in for ToolContext: lookup_order only reads user_id."""
    return SimpleNamespace(user_id=user_id)


def test_search_faq_finds_refund_timing():
    result = search_faq("How long does a refund take?")
    assert result["status"] == "found"
    assert "7 business days" in result["answers"][0]["a"]


@pytest.mark.parametrize("question", ["zebra", "Do you sell garden furniture?", None])
def test_search_faq_admits_when_it_has_nothing(question):
    assert search_faq(question)["status"] == "not_found"


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("Do I pay for delivery?", "Delivery is free"),
        ("Do you sell gift cards?", "Not at the moment"),
        ("Do you deliver to Spain?", "most of the EU"),
        ("I don’t want it. Can I return it?", "5% restocking fee"),
    ],
)
def test_search_faq_puts_the_right_answer_first(question, answer):
    assert answer in search_faq(question)["answers"][0]["a"]


def test_lookup_order_for_olivia():
    result = lookup_order("wh-10417", as_user("olivia"))
    assert result["status"] == "found"
    assert result["order"]["customer"] == "Olivia Bennett"
    assert result["paid"] == "59.99"
    assert "photo" in result["guidance"]


def test_lookup_order_paid_includes_discount():
    assert (
        lookup_order("WH-10399", as_user("ananya"))["paid"] == "67.50"
    )  # Ananya: 5 x $15 less 10%


def test_unknown_order():
    assert lookup_order("WH-99999", as_user("olivia"))["status"] == "not_found"


def test_policy_mentions_the_limit():
    assert "$500.00" in get_refund_policy()["policy"]


@pytest.mark.asyncio
async def test_agent_calls_lookup_order():
    model = ScriptedLlm(replies=[("lookup_order", {"order_id": "WH-10417"}), "Sorry, Olivia."])
    agent = root_agent.model_copy(update={"model": model})
    sessions = InMemorySessionService()
    runner = Runner(
        app_name="wendlow_support",
        agent=agent,
        session_service=sessions,
        artifact_service=InMemoryArtifactService(),
    )
    session = await sessions.create_session(app_name="wendlow_support", user_id="olivia")
    responses = []
    async for event in runner.run_async(
        user_id="olivia", session_id=session.id, new_message=user_message("Order WH-10417 broke")
    ):
        for fr in event.get_function_responses():
            responses.append(fr.response)
    assert responses[0]["order"]["customer"] == "Olivia Bennett"
    # The tool result went back to the model on its second call.
    assert len(model.requests) == 2


def test_someone_elses_order_is_not_found():
    assert lookup_order("WH-10452", as_user("olivia"))["status"] == "not_found"


def test_unknown_user_sees_no_orders():
    assert lookup_order("WH-10417", as_user("stranger"))["status"] == "not_found"
