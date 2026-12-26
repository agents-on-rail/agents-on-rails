"""Chapter 10: the calculator is a helper, so its failures never stop a conversation."""

from types import SimpleNamespace

import pytest

from tests.fakes import ScriptedLlm
from tests.helpers import run_once
from wendlow_support.agents import calculator, refund_agent
from wendlow_support.callbacks import NO_CALCULATION, calculator_failed, calculator_must_answer

SUM = ("calculator", {"request": "12.82 + 12.82"})


class Broken(ScriptedLlm):
    async def generate_content_async(self, llm_request, stream=False):
        raise ConnectionError("the model is down")
        yield


async def ask(helper, call=SUM):
    """Run the refund agent, with its real calculator and callbacks, on scripted models."""
    bot = refund_agent.model_copy(update={"model": ScriptedLlm(replies=[call, "Noted."])})
    before, calculator.model = calculator.model, helper
    try:
        return await run_once(bot, "How much for one now and one later?", user_id="ananya")
    finally:
        calculator.model = before


def results(events):
    return [fr.response for e in events for fr in e.get_function_responses()]


@pytest.mark.asyncio
async def test_the_answer_comes_back_and_its_call_is_counted():
    helper = ScriptedLlm(model="gemini-scripted", replies=["25.64"])
    events, session = await ask(helper)
    assert results(events) == [{"result": "25.64"}]
    assert session.state["model_calls"] == 3  # two by the refund agent, one by the calculator


@pytest.mark.asyncio
async def test_the_calculator_never_sees_a_card_number():
    helper = ScriptedLlm(model="gemini-scripted", replies=["25.64"])
    await ask(helper, ("calculator", {"request": "4111 1111 1111 1111 paid 12.82 + 12.82"}))
    seen = str(helper.requests[0].contents)
    assert "4111 1111" not in seen and "[card ending 1111]" in seen


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "helper",
    [
        Broken(model="gemini-scripted"),
        ScriptedLlm(model="gemini-scripted", replies=[""]),
        ScriptedLlm(model="gemini-scripted", replies=["I can't do that."]),
    ],
)
async def test_no_answer_is_reported_and_the_conversation_goes_on(helper):
    events, _ = await ask(helper)
    assert results(events) == [NO_CALCULATION]
    assert events[-1].content.parts[0].text == "Noted."


def test_other_tools_are_left_alone():
    other = SimpleNamespace(name="get_refund_policy")
    assert calculator_failed(other, {}, None, ConnectionError("down")) is None
    assert calculator_must_answer(other, {}, None, "") is None
