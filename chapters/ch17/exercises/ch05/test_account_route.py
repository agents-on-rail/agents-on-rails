import pytest

from exercises.ch05 import account_route as ar
from tests.fakes import ScriptedLlm
from tests.helpers import run_once, texts


def scripted(agent, reply):
    return agent.model_copy(update={"model": ScriptedLlm(replies=[reply])})


@pytest.mark.asyncio
@pytest.mark.parametrize("in_map,answered_by", [(True, "account_agent"), (False, "general_agent")])
async def test_account_requests(monkeypatch, in_map, answered_by):
    monkeypatch.setattr(ar, "classifier", scripted(ar.classifier, '{"category": "account"}'))
    for name in ("account_agent", "general_agent", "refund_agent", "technical_agent"):
        monkeypatch.setattr(ar, name, scripted(getattr(ar, name), f"{name} reply"))
    events, session = await run_once(ar.build(in_map), "Please delete my account")
    assert texts(events, answered_by) == [f"{answered_by} reply"]
    assert "last_ticket" in session.state
