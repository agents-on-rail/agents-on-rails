"""Chapter 16: which replies count as promises, and card numbers masked before they are stored."""

import pytest
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin
from google.genai import types

from tests.fakes import ScriptedLlm
from tests.helpers import run_app
from wendlow_support import agents, callbacks, guardrails
from wendlow_support.guardrails import PROMISES, WendlowPolicyPlugin


@pytest.mark.parametrize(
    "reply",
    [
        "I promise you a refund.",
        "We’ll guarantee delivery by Friday.",
        "That's a legally binding offer.",
        "Take 20% off your next order!",
        "I can give you a 15% discount.",
        "You'll get an extra 10% discount.",
    ],
)
def test_promises_are_caught(reply):
    assert PROMISES.search(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "A 10% discount was applied to your order, so you paid $13.50 per mug.",
        "With your 10% discount and the 5% restocking fee, you get $25.65 back.",
        "I can't promise a delivery date.",
    ],
)
def test_facts_about_an_order_are_not_promises(reply):
    assert not PROMISES.search(reply)


@pytest.mark.parametrize("card", ["4111 1111 1111 1234", "3782-822463-11234"])
@pytest.mark.asyncio
async def test_card_numbers_are_masked_before_they_are_stored(card):
    model = ScriptedLlm(replies=["Please don't send card numbers."])
    agent = agents.general_agent.model_copy(update={"model": model})
    app = App(
        name="wendlow_support",
        root_agent=agent,
        plugins=[WendlowPolicyPlugin(), SaveFilesAsArtifactsPlugin()],
    )
    photo = types.Part(
        inline_data=types.Blob(mime_type="image/jpeg", data=b"\xff\xd8", display_name="jug.jpg")
    )
    files = InMemoryArtifactService()
    parts = [types.Part(text=f"My card is {card}."), photo]
    _, session = await run_app(app, parts, artifact_service=files)
    stored = session.model_dump_json()
    assert card not in stored and "[card ending 1234]" in stored
    assert "jug.jpg" in await files.list_artifact_keys(
        app_name="wendlow_support", user_id="olivia", session_id=session.id
    )  # the next plugin still ran


def test_the_agent_and_the_app_mask_the_same_numbers():
    assert callbacks.CARD.pattern == guardrails.CARD.pattern
