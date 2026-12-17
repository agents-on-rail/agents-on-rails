import pytest
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from exercises.ch07.temp_state import flow
from services import tickets
from tests.helpers import run_once


@pytest.mark.asyncio
async def test_long_message_is_flagged_and_temp_is_not_saved():
    _, session = await run_once(flow, "x" * 600)
    assert tickets.TICKETS[-1]["summary"].startswith("[long message]")
    assert "temp:message_length" not in session.state


@pytest.mark.asyncio
async def test_open_tickets_carry_over(tmp_path):
    sessions = SqliteSessionService(db_path=str(tmp_path / "s.db"))
    await run_once(flow, "first", user_id="ananya", session_service=sessions)
    _, second = await run_once(flow, "second", user_id="ananya", session_service=sessions)
    assert len(second.state["user:open_tickets"]) == 2
