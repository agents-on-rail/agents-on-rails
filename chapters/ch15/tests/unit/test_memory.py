"""Chapter 8: conversations are filed in memory and found again in a later session."""

import pytest
from google.adk.memory import InMemoryMemoryService
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm
from tests.helpers import run_once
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
