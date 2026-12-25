"""Chapter 4: every message is checked, answered and logged."""

import pytest
from google.adk import Workflow
from google.adk.artifacts import InMemoryArtifactService
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from services import tickets
from tests.fakes import ScriptedLlm
from tests.helpers import run_chat, run_once, texts
from wendlow_support import agents
from wendlow_support.agents import general_agent as support_agent
from wendlow_support.nodes import identify_customer, log_ticket


def bot_with(replies):
    agent = support_agent.model_copy(update={"model": ScriptedLlm(replies=replies)})
    edges = [("START", identify_customer, agent, log_ticket)]
    return Workflow(name="wendlow_support", edges=edges), agent


@pytest.mark.asyncio
async def test_every_message_is_logged():
    bot, _ = bot_with(["Sorry to hear that, Olivia. Could you send a photo?"])
    before = len(tickets.TICKETS)
    events, session = await run_once(bot, "My blender from order WH-10417 arrived cracked")
    assert len(tickets.TICKETS) == before + 1
    assert session.state["user:customer_name"] == "Olivia Bennett"
    assert session.state["last_ticket"] == tickets.TICKETS[-1]["ticket_id"]
    assert texts(events, "general_agent") == ["Sorry to hear that, Olivia. Could you send a photo?"]


@pytest.mark.asyncio
async def test_message_without_order_is_still_logged():
    bot, _ = bot_with(["Delivery is free on every order."])
    before = len(tickets.TICKETS)
    _, session = await run_once(bot, "Do you charge for delivery?")
    assert len(tickets.TICKETS) == before + 1
    assert "order_id" not in session.state


@pytest.mark.asyncio
async def test_agent_sees_the_customer_in_its_instruction():
    bot, agent = bot_with(["Hello Olivia"])
    await run_once(bot, "Hi, order WH-10417")
    assert "Customer: Olivia Bennett" in agent.model.requests[0].config.system_instruction


def seen_by(agent, request: int) -> list[str]:
    """The text of the conversation the model was shown, message by message."""
    contents = agent.model.requests[request].contents
    return [p.text for c in contents for p in c.parts or [] if p.text]


@pytest.mark.asyncio
async def test_agent_sees_the_earlier_messages():
    bot, agent = bot_with(["Could you send a photo?", "That's fine."])
    await run_chat(
        bot,
        "My blender from WH-10417 arrived cracked",
        "I don't have a photo",
        artifact_service=InMemoryArtifactService(),
    )
    assert seen_by(agent, 1) == [
        "My blender from WH-10417 arrived cracked",
        "Could you send a photo?",
        "I don't have a photo",  # once, not twice
    ]


@pytest.mark.asyncio
async def test_a_photo_sent_with_text_reaches_the_agent():
    bot, agent = bot_with(["Thank you."])
    photo = types.Part.from_bytes(data=b"a photo", mime_type="image/jpeg")
    message = types.Content(role="user", parts=[types.Part(text="Here it is"), photo])
    await run_chat(bot, message, artifact_service=InMemoryArtifactService())
    parts = [p for c in agent.model.requests[0].contents for p in c.parts]
    assert any(p.inline_data and p.inline_data.data == b"a photo" for p in parts)


@pytest.mark.asyncio
async def test_ticket_holds_the_question_and_the_reply():
    bot, _ = bot_with(["I'm sorry. Are you all right?"])
    await run_once(bot, "It smells of burning and hurt my hand")
    assert tickets.TICKETS[-1]["request"] == "It smells of burning and hurt my hand"
    assert tickets.TICKETS[-1]["summary"] == "I'm sorry. Are you all right?"


class BlockedLlm(ScriptedLlm):
    """A model whose reply was blocked: an error code, and no content."""

    async def generate_content_async(self, llm_request, stream=False):
        yield LlmResponse(error_code="SAFETY", error_message="blocked")


@pytest.mark.asyncio
async def test_a_blocked_reply_is_still_logged():
    agent = support_agent.model_copy(update={"model": BlockedLlm()})
    edges = [("START", identify_customer, agent, log_ticket)]
    before = len(tickets.TICKETS)
    await run_once(Workflow(name="wendlow_support", edges=edges), "Hello")
    assert len(tickets.TICKETS) == before + 1
    assert tickets.TICKETS[-1]["request"] == "Hello"


@pytest.mark.asyncio
async def test_an_unknown_order_clears_the_old_one():
    bot, _ = bot_with(["Hello", "I can't find it"])
    _, session = await run_chat(
        bot, "About WH-10417", "Where is WH-99999?", artifact_service=InMemoryArtifactService()
    )
    assert session.state["order_id"] is None


@pytest.mark.parametrize(
    "agent", [agents.refund_agent, agents.technical_agent, agents.general_agent]
)
def test_every_specialist_sees_the_conversation(agent):
    # Without this setting, ADK shows an agent on a workflow only its own step's input.
    assert "include_contents" in agent.model_fields_set and agent.include_contents == "default"


@pytest.mark.asyncio
async def test_a_card_number_never_reaches_the_ticket():
    bot, _ = bot_with(["Thank you."])
    _, session = await run_once(bot, "Refund it to 4111 1111 1111 1111 please")
    assert tickets.TICKETS[-1]["request"] == "Refund it to [card ending 1111] please"
    assert session.state["request_text"] == "Refund it to [card ending 1111] please"
