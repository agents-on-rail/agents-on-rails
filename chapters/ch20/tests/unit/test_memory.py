"""Chapter 8: conversations are filed in memory and found again in a later session."""

import asyncio

import pytest
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support import archive
from wendlow_support.agent import root_agent


def scripted_bot(category, agent_name, agent_reply, classifier_replies=None):
    graph = root_agent.model_copy(deep=True)
    models = {}
    for node in graph.graph.nodes:
        if getattr(node, "name", None) == "classifier":
            node.model = ScriptedLlm(replies=[f'{{"category": "{category}"}}'])
        if getattr(node, "name", None) == agent_name:
            node.model = models[agent_name] = ScriptedLlm(replies=[agent_reply])
    return graph, models


@pytest.mark.asyncio
async def test_last_weeks_conversation_reaches_the_technical_agent():
    memory = InMemoryMemoryService()
    sessions = InMemorySessionService()
    first, _ = scripted_bot("technical", "technical_agent", "Try holding the pairing button.")
    await run_once(
        first,
        "The Wendlow app crashes when I pair my kettle",
        user_id="ethan",
        session_service=sessions,
        memory_service=memory,
    )
    second, models = scripted_bot("technical", "technical_agent", "Same issue as last week?")
    await run_once(
        second,
        "The app crashes again when I pair the kettle",
        user_id="ethan",
        session_service=sessions,
        memory_service=memory,
    )
    request = models["technical_agent"].requests[0]
    sent = " ".join(p.text for c in request.contents for p in c.parts if p.text)
    assert "pairing button" in sent  # preloaded from last week's conversation


@pytest.mark.asyncio
async def test_memory_is_kept_per_customer():
    memory = InMemoryMemoryService()
    first, _ = scripted_bot("technical", "technical_agent", "Try holding the pairing button.")
    await run_once(first, "The app crashes when pairing", user_id="ethan", memory_service=memory)
    found = await memory.search_memory(app_name="wendlow_support", user_id="sofia", query="pairing")
    assert found.memories == []


class BrokenMemory(InMemoryMemoryService):
    async def add_session_to_memory(self, session):
        raise ConnectionError("memory is down")


@pytest.mark.asyncio
async def test_the_ticket_is_kept_when_memory_is_down():
    bot, _ = scripted_bot("general", "general_agent", "Delivery is free.")
    _, session = await run_once(
        bot, "Is delivery free?", user_id="ethan", memory_service=BrokenMemory()
    )
    assert session.state["last_ticket"] in session.state["user:open_tickets"]


@pytest.mark.asyncio
@pytest.mark.parametrize("category", ["refund", "technical", "general"])
async def test_every_route_is_filed(category):
    memory = InMemoryMemoryService()
    bot, _ = scripted_bot(category, f"{category}_agent", "Let me look into the blender.")
    await run_once(bot, "It is about my blender", memory_service=memory)
    found = await memory.search_memory(
        app_name="wendlow_support", user_id="olivia", query="blender"
    )
    assert len(found.memories) == 2  # the message and the reply


@pytest.mark.asyncio
async def test_visitors_without_an_account_are_not_filed():
    memory = InMemoryMemoryService()
    bot, _ = scripted_bot("general", "general_agent", "Delivery is free.")
    await run_once(bot, "Deliver to 12 Elm Street?", user_id="user", memory_service=memory)
    found = await memory.search_memory(
        app_name="wendlow_support", user_id="user", query="Elm Street"
    )
    assert found.memories == []


async def ask_again(memory):
    """A general question, for which the model decides to search past conversations."""
    bot, models = scripted_bot("general", "general_agent", ("load_memory", {"query": "charged"}))
    models["general_agent"].replies.append("Let me check that for you.")
    _, session = await run_once(bot, "As I asked last time?", memory_service=memory)
    found = models["general_agent"].requests[1].contents[-1].parts[0].function_response.response
    return str(found), session


@pytest.mark.asyncio
async def test_the_general_agent_finds_an_earlier_message_with_its_card_number_masked():
    # A space, nothing, a hyphen, a long dash, a tab, a new line, a non-breaking space:
    for between in (" ", "", "-", "\u2013", "\t", "\n", "\u00a0"):
        memory = InMemoryMemoryService()
        bot, _ = scripted_bot("general", "general_agent", "Sorry about that.")
        card = between.join(["4111", "1111", "1111", "1234"])
        await run_once(bot, f"Card {card} was charged twice", memory_service=memory)
        found, _ = await ask_again(memory)
        assert "charged twice" in found and "[card ending 1234]" in found, repr(between)
        assert "1111" not in found, repr(between)


class NoSearch(InMemoryMemoryService):
    async def search_memory(self, **kwargs):
        raise ConnectionError("memory is down")


@pytest.mark.asyncio
@pytest.mark.parametrize("memory", [NoSearch(), None])
async def test_a_failed_search_still_ends_with_a_reply_and_a_ticket(memory):
    found, session = await ask_again(memory)
    assert "can't be searched" in found
    assert session.state["last_reply"] == "Let me check that for you."
    assert session.state["last_ticket"] in session.state["user:open_tickets"]


class SlowMemory(InMemoryMemoryService):
    async def add_session_to_memory(self, session):
        await asyncio.sleep(1)


class WrongSetting(InMemoryMemoryService):
    async def add_session_to_memory(self, session):
        raise ValueError("Agent Engine ID is required")


@pytest.mark.asyncio
@pytest.mark.parametrize("memory", [SlowMemory(), WrongSetting(), None])
async def test_a_conversation_that_is_not_filed_leaves_a_line_in_the_log(
    memory, monkeypatch, caplog
):
    monkeypatch.setattr(archive, "WAIT_SECONDS", 0.05)
    bot, _ = scripted_bot("general", "general_agent", "Delivery is free.")
    _, session = await run_once(bot, "Is delivery free?", memory_service=memory)
    assert session.state["last_ticket"]
    assert "conversation not filed in memory" in caplog.text
