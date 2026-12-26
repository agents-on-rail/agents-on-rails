from types import SimpleNamespace

import pytest

from exercises.ch16.courier import READ_ONLY, courier
from wendlow_support.guardrails import ALLOWED_TOOLS, WendlowPolicyPlugin


@pytest.mark.asyncio
async def test_toolset_makes_one_tool_per_operation():
    names = {t.name for t in await courier.get_tools(None)}
    assert names == {"get_parcel_status", "redirect_parcel"}  # redirect exists in the API...


@pytest.mark.asyncio
async def test_the_policy_lets_only_the_read_only_tool_through(monkeypatch):
    allowed = ALLOWED_TOOLS["technical_agent"] | READ_ONLY
    monkeypatch.setitem(ALLOWED_TOOLS, "technical_agent", allowed)
    technical = SimpleNamespace(agent_name="technical_agent")
    let_through = set()
    for tool in await courier.get_tools(None):
        answer = await WendlowPolicyPlugin().before_tool_callback(
            tool=tool, tool_args={}, tool_context=technical
        )
        if answer is None:  # None means: go ahead
            let_through.add(tool.name)
    assert let_through == {"get_parcel_status"}  # ...but the plugin denies it
