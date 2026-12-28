"""Chapter 17: services chosen by URI, so a restart does not lose the conversation."""

import pytest
from google.adk import sessions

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


def test_every_service_follows_its_address(monkeypatch, tmp_path):
    class Database:  # sqlalchemy is only in the deployed image
        def __init__(self, db_url):
            self.db_url = db_url

    address = "postgresql+asyncpg://wendlow@/wendlow"
    monkeypatch.setitem(vars(sessions), "DatabaseSessionService", Database)
    monkeypatch.setenv("WENDLOW_SESSION_URI", address)
    monkeypatch.setenv("WENDLOW_ARTIFACT_URI", f"file://{tmp_path}")
    monkeypatch.setenv("WENDLOW_MEMORY_URI", f"sqlite:///{tmp_path}/memory.db")
    runner = client.make_runner()
    assert runner.session_service.db_url == address
    assert type(runner.artifact_service).__name__ == "FileArtifactService"
    assert type(runner.memory_service).__name__ == "SqliteMemoryService"


@pytest.mark.parametrize(
    "name", ["WENDLOW_SESSION_URI", "WENDLOW_ARTIFACT_URI", "WENDLOW_MEMORY_URI"]
)
def test_a_mistyped_address_stops_the_start(monkeypatch, name):
    monkeypatch.setenv(name, "gcs://wendlow:secret@bucket")
    with pytest.raises(ValueError, match=name) as failure:
        client.make_runner()
    assert "secret" not in str(failure.value)


@pytest.mark.parametrize("name", ["WENDLOW_SESSION_URI", "WENDLOW_MEMORY_URI"])
@pytest.mark.parametrize("address", ["sqlite://", "sqlite://sessions.db", "sqlite:sessions.db"])
def test_sqlite_with_too_few_slashes_stops_the_start(monkeypatch, name, address):
    monkeypatch.setenv(name, address)  # ADK would keep the sessions in memory, and not say so
    with pytest.raises(ValueError, match=f"{name}: sqlite needs three slashes"):
        client.make_runner()


def test_a_blank_address_means_in_memory(monkeypatch):
    monkeypatch.setenv("WENDLOW_SESSION_URI", " ")
    runner = client.make_runner()
    assert type(runner.session_service).__name__ == "InMemorySessionService"
