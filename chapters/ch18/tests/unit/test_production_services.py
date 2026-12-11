"""Chapter 17: services chosen by URI, so a restart does not lose the conversation."""

import pytest

from wendlow_support import client


@pytest.mark.asyncio
async def test_in_memory_by_default(monkeypatch):
    for name in ("WENDLOW_SESSION_URI", "WENDLOW_ARTIFACT_URI", "WENDLOW_MEMORY_URI"):
        monkeypatch.delenv(name, raising=False)
    runner = client.make_runner()
    assert type(runner.session_service).__name__ == "InMemorySessionService"


@pytest.mark.asyncio
async def test_a_session_survives_a_restart(monkeypatch, tmp_path):
    monkeypatch.setenv("WENDLOW_SESSION_URI", f"sqlite:///{tmp_path}/sessions.db")
    first = client.make_runner()
    session = await first.session_service.create_session(
        app_name="wendlow_support", user_id="olivia", state={"order_id": "WH-10417"}
    )
    restarted = client.make_runner()  # a new process would build a new Runner like this
    again = await restarted.session_service.get_session(
        app_name="wendlow_support", user_id="olivia", session_id=session.id
    )
    assert again.state["order_id"] == "WH-10417"
