"""Chapter 7: state scopes, persistence across sessions, and rewinding."""

import pytest
from google.adk import Runner, Workflow
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from tests.fakes import ScriptedLlm, user_message
from tests.helpers import run_once
from wendlow_support.agent import root_agent
from wendlow_support.nodes import identify_customer


def scripted_bot(n_conversations: int):
    """The real workflow, with every model replaced by a script for n conversations."""
    replies = {
        "classifier": ['{"category": "general"}'] * n_conversations,
        "general_agent": ["Happy to help."] * n_conversations,
    }
    graph = root_agent.model_copy(deep=True)
    for node in graph.graph.nodes:
        if getattr(node, "name", None) in replies:
            node.model = ScriptedLlm(replies=list(replies[node.name]))
    return graph


@pytest.mark.asyncio
async def test_user_state_survives_into_a_new_session(tmp_path):
    sessions = SqliteSessionService(db_path=str(tmp_path / "sessions.db"))
    bot = scripted_bot(2)
    _, first = await run_once(bot, "Do you deliver to Ireland?", session_service=sessions)
    _, second = await run_once(bot, "And to Spain?", session_service=sessions)
    assert first.id != second.id
    assert second.state["user:customer_name"] == "Olivia Bennett"
    assert len(second.state["user:open_tickets"]) == 2  # one ticket from each conversation
    assert "request_text" in second.state and second.state["request_text"] == "And to Spain?"


@pytest.mark.asyncio
async def test_someone_elses_order_is_not_recorded():
    _, session = await run_once(scripted_bot(1), "About order WH-10452", user_id="olivia")
    assert session.state["order_id"] is None  # WH-10452 is Sofía's


@pytest.mark.asyncio
async def test_rewind_restores_session_state():
    sessions = InMemorySessionService()
    step = Workflow(name="identify_only", edges=[("START", identify_customer)])
    runner = Runner(app_name="wendlow_support", agent=step, session_service=sessions)
    s = await sessions.create_session(app_name="wendlow_support", user_id="olivia")
    async for _ in runner.run_async(
        user_id="olivia", session_id=s.id, new_message=user_message("first")
    ):
        pass
    events = []
    async for e in runner.run_async(
        user_id="olivia", session_id=s.id, new_message=user_message("second")
    ):
        events.append(e)
    await runner.rewind_async(
        user_id="olivia", session_id=s.id, rewind_before_invocation_id=events[0].invocation_id
    )
    s = await sessions.get_session(app_name="wendlow_support", user_id="olivia", session_id=s.id)
    assert s.state["request_text"] == "first"
