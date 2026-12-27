"""Chapter 2: the first agent is defined as the book describes."""

import pytest
from google.adk import Runner
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService

from tests.fakes import ScriptedLlm, user_message
from wendlow_support import agents
from wendlow_support.agent import root_agent as bot
from wendlow_support.agents import refund_agent as root_agent


def test_root_agent_definition():
    assert bot.name == "wendlow_support"
    assert root_agent.name == "refund_agent"
    assert "Wendlow Home" in root_agent.instruction
    assert "Never promise a refund" in root_agent.instruction


@pytest.mark.asyncio
async def test_agent_replies_with_a_scripted_model():
    agent = root_agent.model_copy(update={"model": ScriptedLlm(replies=["Hello Olivia!"])})
    sessions = InMemorySessionService()
    runner = Runner(
        app_name="wendlow_support",
        agent=agent,
        session_service=sessions,
        artifact_service=InMemoryArtifactService(),
    )
    session = await sessions.create_session(app_name="wendlow_support", user_id="olivia")
    texts = []
    async for event in runner.run_async(
        user_id="olivia", session_id=session.id, new_message=user_message("Hi, I'm Olivia")
    ):
        if event.content and event.content.parts and event.content.parts[0].text:
            texts.append(event.content.parts[0].text)
    assert texts == ["Hello Olivia!"]


@pytest.mark.parametrize("name", ["refund_agent", "technical_agent", "general_agent"])
def test_every_specialist_is_told_to_say_it_is_an_ai(name):
    assert "Never claim to be a person" in getattr(agents, name).instruction
