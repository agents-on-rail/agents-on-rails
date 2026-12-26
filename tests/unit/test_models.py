"""Chapter 12: a model per job, pinned versions, and a fallback where a weaker answer is fine."""

import pytest
from google.adk.models import FallbackModel

from tests.fakes import ScriptedLlm, UnavailableLlm
from tests.helpers import run_once, texts
from wendlow_support.agents import (
    calculator,
    classifier,
    general_agent,
    refund_agent,
    technical_agent,
)
from wendlow_support.models import FAST, STANDARD

AGENTS = [classifier, calculator, refund_agent, technical_agent, general_agent]


def names(model):
    if isinstance(model, FallbackModel):
        return [m if isinstance(m, str) else m.model for m in model.models]
    return [model if isinstance(model, str) else model.model]


def test_every_model_is_pinned():
    for agent in AGENTS:
        for name in names(agent.model):
            assert not name.endswith("-latest"), f"{agent.name} uses an alias: {name}"


def test_a_model_per_job():
    assert names(classifier.model) == [FAST, STANDARD]  # its backup is the better model
    assert names(refund_agent.model) == [STANDARD]  # money: no fallback to a weaker model
    assert names(technical_agent.model) == names(calculator.model) == [STANDARD]
    assert names(general_agent.model) == [STANDARD, FAST]


def test_every_model_retries_and_has_a_time_limit():
    for agent in AGENTS:
        model = agent.model
        for m in model.models if isinstance(model, FallbackModel) else [model]:
            assert m.retry_options.attempts == 3
            assert m.client_kwargs["http_options"].timeout == 180_000


@pytest.mark.asyncio
async def test_falls_back_when_the_service_is_unavailable():
    down = UnavailableLlm()
    backup = ScriptedLlm(replies=["We open at 9am."])
    agent = general_agent.model_copy(update={"model": FallbackModel(models=[down, backup])})
    events, _ = await run_once(agent, "When do you open?")
    assert down.calls == 1 and texts(events, "general_agent") == ["We open at 9am."]


@pytest.mark.asyncio
async def test_does_not_fall_back_on_a_bad_request():
    down = UnavailableLlm(status=400)
    backup = ScriptedLlm(replies=["never used"])
    agent = general_agent.model_copy(update={"model": FallbackModel(models=[down, backup])})
    events, _ = await run_once(agent, "When do you open?")
    assert backup.replies == ["never used"]
    assert "try again" in texts(events, "general_agent")[-1]
