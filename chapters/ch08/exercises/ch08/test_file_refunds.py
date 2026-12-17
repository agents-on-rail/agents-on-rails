import pytest
from google.adk.memory import InMemoryMemoryService

from exercises.ch08.file_refunds import refund_agent_with_memory
from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import general_agent


@pytest.mark.asyncio
async def test_refund_conversation_is_filed():
    memory = InMemoryMemoryService()
    agent = refund_agent_with_memory.model_copy(
        update={"model": ScriptedLlm(replies=["Your blender refund is being processed."])}
    )
    await run_once(agent, "Refund for my cracked blender", memory_service=memory)
    found = await memory.search_memory(
        app_name="wendlow_support", user_id="olivia", query="blender refund"
    )
    assert found.memories


@pytest.mark.asyncio
async def test_general_conversation_is_not_filed():
    memory = InMemoryMemoryService()
    agent = general_agent.model_copy(
        update={"model": ScriptedLlm(replies=["Delivery is free on every order."])}
    )
    await run_once(agent, "Do you charge for delivery?", memory_service=memory)
    found = await memory.search_memory(
        app_name="wendlow_support", user_id="olivia", query="delivery"
    )
    assert not found.memories
