import pytest

from exercises.ch16.courier import READ_ONLY, courier
from wendlow_support.guardrails import ALLOWED_TOOLS


@pytest.mark.asyncio
async def test_toolset_makes_one_tool_per_operation():
    names = {t.name for t in await courier.get_tools(None)}
    assert READ_ONLY < names  # redirect exists in the API...
    assert any("redirect" in n for n in names)


def test_only_the_read_only_tool_would_be_allowed():
    allowed = ALLOWED_TOOLS["technical_agent"] | READ_ONLY
    assert not any("redirect" in n for n in allowed)  # ...but never on the allow list
