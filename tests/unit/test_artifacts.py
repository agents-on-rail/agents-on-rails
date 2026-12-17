"""Chapter 9: no refund for damage without a photo; tickets are kept as artifacts."""

import pytest
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.genai import types

from services import payments
from tests.fakes import ScriptedLlm
from tests.helpers import run_app
from wendlow_support.agent import root_agent
from wendlow_support.agents import refund_agent

REFUND = ("issue_refund", {"order_id": "WH-10417", "amount": "59.99", "reason": "cracked jug"})
PHOTO = types.Part(
    inline_data=types.Blob(mime_type="image/jpeg", data=b"\xff\xd8fake", display_name="jug.jpg")
)


def refund_app():
    agent = refund_agent.model_copy(update={"model": ScriptedLlm(replies=[REFUND, "Done."])})
    return App(name="wendlow_support", root_agent=agent, plugins=[SaveFilesAsArtifactsPlugin()])


def tool_results(events):
    return [fr.response for e in events for fr in e.get_function_responses()]


@pytest.mark.asyncio
async def test_damage_refund_without_photo_is_refused():
    before = len(payments.REFUNDS)
    events, _ = await run_app(
        refund_app(),
        [types.Part(text="My jug cracked")],
        artifact_service=InMemoryArtifactService(),
    )
    assert tool_results(events)[-1]["status"] == "needs_photo"
    assert len(payments.REFUNDS) == before


@pytest.mark.asyncio
async def test_damage_refund_with_photo_goes_through():
    payments.REFUNDS.clear()
    events, _ = await run_app(
        refund_app(),
        [types.Part(text="My jug cracked"), PHOTO],
        artifact_service=InMemoryArtifactService(),
    )
    assert tool_results(events)[-1]["status"] == "refunded"


@pytest.mark.asyncio
async def test_every_ticket_is_saved_as_an_artifact():
    graph = root_agent.model_copy(deep=True)
    for node in graph.graph.nodes:
        if getattr(node, "name", None) == "classifier":
            node.model = ScriptedLlm(replies=['{"category": "general"}'])
        if getattr(node, "name", None) == "general_agent":
            node.model = ScriptedLlm(replies=["Delivery is free."])
    artifacts = InMemoryArtifactService()
    app = App(name="wendlow_support", root_agent=graph)
    _, session = await run_app(
        app, [types.Part(text="Is delivery free?")], artifact_service=artifacts
    )
    names = await artifacts.list_artifact_keys(
        app_name="wendlow_support", user_id="olivia", session_id=session.id
    )
    assert f"{session.state['last_ticket']}.txt" in names
