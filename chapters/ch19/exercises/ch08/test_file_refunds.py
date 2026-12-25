import pytest
from google.adk.memory import InMemoryMemoryService

from exercises.ch08.file_refunds import refund_agent_with_memory
from tests.fakes import ScriptedLlm
from tests.helpers import run_once, texts


def scripted_refund_agent():
    return refund_agent_with_memory.model_copy(
        update={"model": ScriptedLlm(replies=["Your blender refund is being processed."])}
    )


@pytest.mark.asyncio
async def test_refund_conversation_is_filed():
    memory = InMemoryMemoryService()
    await run_once(scripted_refund_agent(), "My blender arrived cracked", memory_service=memory)
    found = await memory.search_memory(
        app_name="wendlow_support", user_id="olivia", query="blender"
    )
    assert found.memories


class BrokenMemory(InMemoryMemoryService):
    async def add_session_to_memory(self, session):
        raise ConnectionError("memory is down")


@pytest.mark.asyncio
async def test_the_customer_still_gets_a_reply_when_memory_is_down():
    events, _ = await run_once(
        scripted_refund_agent(), "My blender arrived cracked", memory_service=BrokenMemory()
    )
    assert texts(events, "refund_agent") == ["Your blender refund is being processed."]
