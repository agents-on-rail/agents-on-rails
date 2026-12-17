"""Chapter 4: every conversation is identified, answered and logged."""

import pytest
from google.adk import Workflow

from services import tickets
from tests.fakes import ScriptedLlm
from tests.helpers import run_once, texts
from wendlow_support.agents import general_agent as support_agent
from wendlow_support.nodes import identify_customer, log_ticket


def bot_with(replies):
    agent = support_agent.model_copy(update={"model": ScriptedLlm(replies=replies)})
    edges = [("START", identify_customer, agent, log_ticket)]
    return Workflow(name="wendlow_support", edges=edges), agent


@pytest.mark.asyncio
async def test_every_conversation_is_logged():
    bot, _ = bot_with(["Sorry to hear that, Olivia. Could you send a photo?"])
    before = len(tickets.TICKETS)
    events, session = await run_once(bot, "My blender from order WH-10417 arrived cracked")
    assert len(tickets.TICKETS) == before + 1
    assert session.state["customer_name"] == "Olivia Bennett"
    assert session.state["last_ticket"] == tickets.TICKETS[-1]["ticket_id"]
    assert texts(events, "general_agent") == ["Sorry to hear that, Olivia. Could you send a photo?"]


@pytest.mark.asyncio
async def test_message_without_order_is_still_logged():
    bot, _ = bot_with(["Delivery is free on every order."])
    before = len(tickets.TICKETS)
    _, session = await run_once(bot, "Do you charge for delivery?")
    assert len(tickets.TICKETS) == before + 1
    assert "customer_name" not in session.state


@pytest.mark.asyncio
async def test_agent_sees_the_customer_in_its_instruction():
    bot, agent = bot_with(["Hello Olivia"])
    await run_once(bot, "Hi, order WH-10417")
    assert "Customer: Olivia Bennett" in agent.model.requests[0].config.system_instruction
