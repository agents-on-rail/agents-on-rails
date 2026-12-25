"""Chapter 2: the first agent is defined as the book describes."""

import pytest
from google.adk import Runner
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm, user_message
from wendlow_support.agent import root_agent


def test_root_agent_definition():
    assert root_agent.name == "wendlow_support"
    assert "Wendlow Home" in root_agent.instruction


@pytest.mark.parametrize(
    "promise",
    [
        "You cannot see orders, issue refunds or change anything yet.",
        "Never say that you have done any of these things.",
        "Never promise a refund, a discount, a voucher or a delivery date.",
        "Say that the support team will confirm what happens next.",
    ],
)
def test_the_instruction_keeps_each_promise(promise):
    assert promise in " ".join(root_agent.instruction.split())


def test_the_example_order_number_is_nobodys():
    """The model may repeat the example to any customer, so it can't be a real order."""
    assert "WH-10417" not in root_agent.instruction


@pytest.mark.asyncio
async def test_agent_replies_with_a_scripted_model():
    agent = root_agent.model_copy(update={"model": ScriptedLlm(replies=["Hello Olivia!"])})
    sessions = InMemorySessionService()
    runner = Runner(app_name="wendlow_support", agent=agent, session_service=sessions)
    session = await sessions.create_session(app_name="wendlow_support", user_id="olivia")
    texts = []
    async for event in runner.run_async(
        user_id="olivia", session_id=session.id, new_message=user_message("Hi, I'm Olivia")
    ):
        if event.content and event.content.parts and event.content.parts[0].text:
            texts.append(event.content.parts[0].text)
    assert texts == ["Hello Olivia!"]
