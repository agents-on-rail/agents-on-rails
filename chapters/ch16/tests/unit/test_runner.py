"""Chapter 13: the bot run from our own code, with App settings for long and interrupted runs."""

import asyncio

import pytest
from google.adk import Runner
from google.adk.apps import App
from google.adk.artifacts import InMemoryArtifactService
from google.adk.events import Event
from google.adk.sessions import InMemorySessionService
from google.genai import types

from services import payments, tickets
from tests.fakes import ScriptedLlm
from tests.unit.test_routing import bot
from wendlow_support import summaries
from wendlow_support.agent import app
from wendlow_support.client import CONTACT, RUN_CONFIG, ask, make_runner
from wendlow_support.summaries import SafeSummarizer


def runner_for(*categories: str, events_compaction_config=None, **replies) -> Runner:
    test_app = App(
        name="wendlow_support",
        root_agent=bot(*categories, **replies),
        events_compaction_config=events_compaction_config,
    )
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
    assert app.events_compaction_config.overlap_size == 1
    # A workflow has no model of its own, and ADK's own summarizer has no checks.
    assert isinstance(app.events_compaction_config.summarizer, SafeSummarizer)
    assert app.resumability_config.is_resumable
    assert RUN_CONFIG.max_llm_calls == 20


def content(*parts) -> types.Content:
    return types.Content(role="model", parts=list(parts))


LOOK_UP = types.Part(function_call=types.FunctionCall(name="get_refund_policy", args={}))


@pytest.mark.asyncio
async def test_customer_never_sees_a_thought():
    reply = content(types.Part(text="Is it fraud?", thought=True), types.Part(text="Hello!"))
    runner = runner_for("refund", refund_agent=[reply])
    session = await new_session(runner)
    assert await ask(runner, "olivia", session.id, "Hi") == ["Hello!"]


@pytest.mark.asyncio
async def test_customer_sees_only_the_final_response():
    first = content(types.Part(text="Checking the policy."), LOOK_UP)
    runner = runner_for("refund", refund_agent=[first, "Done."])
    session = await new_session(runner)
    assert await ask(runner, "olivia", session.id, "Hi") == ["Done."]


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", ["", types.Content(role="model")])
async def test_customer_is_answered_when_the_model_says_nothing(reply):
    runner = runner_for("refund", refund_agent=[reply])
    session = await new_session(runner)
    [answer] = await ask(runner, "olivia", session.id, "Hi")
    assert "try again in a few minutes" in answer


@pytest.fixture
def tickets_down(monkeypatch):
    def fail(**_):
        raise ConnectionError("the ticket system is down")

    monkeypatch.setattr(tickets, "create_ticket", fail)


@pytest.mark.asyncio
async def test_customer_is_answered_when_no_ticket_can_be_saved(tickets_down):
    runner = runner_for("general", general_agent=["I'll pass it on."])
    session = await new_session(runner)
    answers = await ask(runner, "olivia", session.id, "Can I talk to a person?")
    assert answers == ["I'll pass it on.", CONTACT]  # nobody has the request: say how to ask
    session = await runner.session_service.get_session(
        app_name="wendlow_support", user_id="olivia", session_id=session.id
    )
    assert not session.state.get("last_ticket")  # none was saved, so none is named


@pytest.mark.asyncio
async def test_a_paid_refund_is_named_when_no_ticket_can_be_saved(tickets_down, monkeypatch):
    monkeypatch.setattr(payments, "REFUNDS", [])
    mug = {"order_id": "WH-10399", "sku": "PEBBLE-MUG", "quantity": 1, "damaged": False}
    refund = ("refund_partial_return", {**mug, "reason": "changed my mind"})
    runner = runner_for("refund", refund_agent=[refund])  # then the model has no reply
    session = await new_session(runner, "ananya")
    answers = await ask(runner, "ananya", session.id, "I don't want one mug from WH-10399")
    assert len(payments.REFUNDS) == 1
    assert "R-0001" in answers[0] and answers[-1] == CONTACT


async def six_messages(summary, first="Message 1"):
    """Six messages with the bot's own summary settings; return both models' requests."""
    config = app.events_compaction_config
    summarizer = SafeSummarizer(llm=ScriptedLlm(replies=[summary], requests=[]))
    settings = config.model_copy(update={"summarizer": summarizer})
    runner = runner_for(
        *["general"] * 6, general_agent=["ok"] * 6, events_compaction_config=settings
    )
    session = await new_session(runner)
    for text in [first, *(f"Message {n}" for n in range(2, 7))]:
        assert await ask(runner, "olivia", session.id, text) == ["ok"]
    agent = next(n for n in runner.app.root_agent.graph.nodes if n.name == "general_agent")
    sent = " ".join(p.text or "" for c in agent.model.requests[-1].contents for p in c.parts)
    return str(summarizer._llm.requests), sent


@pytest.mark.asyncio
async def test_after_five_messages_the_model_gets_a_summary_without_card_numbers():
    asked, sent = await six_messages("A summary.", first="My card is 4111 1111 1111 1111")
    assert "[card ending 1111]" in asked and "4111 1111" not in asked and "Message 5" in asked
    assert "A summary." in sent and "Message 6" in sent and "Message 5" not in sent


@pytest.mark.asyncio
async def test_a_card_number_on_several_lines_is_masked_in_the_summary():
    asked, _ = await six_messages("A summary.", first="My card is 4111\n1111\t1111\n1111")
    assert "[card ending 1111]" in asked


@pytest.mark.asyncio
async def test_a_card_number_stored_as_a_number_is_masked_and_does_not_stop_the_summary():
    result = types.FunctionResponse(name="look_up", response={"card": 4111111111111111})
    event = Event(author="bot", content=content(types.Part(function_response=result)))
    model = ScriptedLlm(replies=["A summary."], requests=[])
    assert await SafeSummarizer(llm=model).maybe_summarize_events(events=[event])
    assert "[card ending 1111]" in str(model.requests)


@pytest.mark.asyncio
async def test_an_empty_summary_never_replaces_the_conversation():
    _, sent = await six_messages("")
    assert "Message 1" in sent and "Message 5" in sent


@pytest.mark.asyncio
async def test_a_slow_summary_is_given_up(monkeypatch):
    class Slow(ScriptedLlm):
        async def generate_content_async(self, llm_request, stream=False):
            await asyncio.sleep(5)
            yield None

    monkeypatch.setattr(summaries, "SUMMARY_SECONDS", 0.05)
    events = [Event(author="user", content=content(types.Part(text="Hi")))]
    summarizer = SafeSummarizer(llm=Slow())
    async with asyncio.timeout(2):
        assert await summarizer.maybe_summarize_events(events=events) is None


def test_the_service_has_a_place_for_files_and_memories():
    runner = make_runner()
    assert runner.artifact_service and runner.memory_service
