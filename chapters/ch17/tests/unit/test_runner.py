"""Chapter 13: the bot run from our own code, with App settings for long and interrupted runs."""

import asyncio

import pytest
from google.adk import Runner
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.sessions import InMemorySessionService

from tests.unit.test_routing import bot
from wendlow_support.agent import app
from wendlow_support.client import RUN_CONFIG, ask


def runner_for(category: str) -> Runner:
    test_app = App(name="wendlow_support", root_agent=bot(category))
    return Runner(
        app=test_app,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
    )


async def new_session(runner, user_id="olivia"):
    return await runner.session_service.create_session(app_name="wendlow_support", user_id=user_id)


@pytest.mark.asyncio
async def test_customer_sees_only_the_specialists_reply():
    runner = runner_for("refund")
    session = await new_session(runner)
    replies = await ask(runner, "olivia", session.id, "My blender WH-10417 is broken")
    assert replies == ["refund reply"]  # not the classifier's {"category": ...}


@pytest.mark.asyncio
async def test_a_stopped_run_sends_nothing_more():
    runner = runner_for("general")
    session = await new_session(runner)
    stop = asyncio.Event()
    stop.set()  # the customer closed the chat before we started
    assert await ask(runner, "olivia", session.id, "Hello", stop=stop) == []


def test_app_settings():
    assert app.events_compaction_config.compaction_interval == 5
    assert app.events_compaction_config.summarizer is not None  # a workflow has no model
    assert app.resumability_config.is_resumable
    assert RUN_CONFIG.max_llm_calls == 20
