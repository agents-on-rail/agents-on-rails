"""Chapter 16: which replies count as promises, and card numbers masked before they are stored."""

from types import SimpleNamespace

import pytest
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from tests.fakes import ScriptedLlm
from tests.helpers import run_app
from wendlow_support import agents, callbacks, guardrails
from wendlow_support.guardrails import PROMISES, WendlowPolicyPlugin
from wendlow_support.uploads import SaveUploads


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
        plugins=[WendlowPolicyPlugin(), SaveUploads()],
    )
    photo = types.Part(
        inline_data=types.Blob(mime_type="image/jpeg", data=b"\xff\xd8\xff", display_name="jug.jpg")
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


@pytest.mark.asyncio
async def test_a_calculation_may_mention_a_discount():
    text = "15.00 with 10% off is 13.50"
    session = SimpleNamespace(events=[])
    for agent, said in (("calculator", text), ("refund_agent", guardrails.SAFE_REPLY)):
        reply = LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))
        context = SimpleNamespace(agent_name=agent, session=session, invocation_id="run")
        await WendlowPolicyPlugin().after_model_callback(
            callback_context=context, llm_response=reply
        )
        assert [p.text for p in reply.content.parts] == [said]


@pytest.mark.asyncio
@pytest.mark.parametrize("asked_for,allowed", [(500, 20), (0, 20), (5, 5)])
async def test_no_run_gets_more_than_twenty_model_calls(asked_for, allowed, monkeypatch):
    monkeypatch.delenv("WENDLOW_AGENTS_PAUSED", raising=False)
    from google.adk.agents.run_config import RunConfig

    context = SimpleNamespace(run_config=RunConfig(max_llm_calls=asked_for))
    await WendlowPolicyPlugin().before_run_callback(invocation_context=context)
    assert context.run_config.max_llm_calls == allowed
