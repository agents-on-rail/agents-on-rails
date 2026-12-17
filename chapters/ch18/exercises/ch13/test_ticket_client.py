import pytest

from exercises.ch13.ticket_client import ask_with_ticket
from tests.unit.test_runner import new_session, runner_for


@pytest.mark.asyncio
async def test_reply_and_ticket_number():
    runner = runner_for("technical")
    session = await new_session(runner, "ethan")
    replies, ticket = await ask_with_ticket(runner, "ethan", session.id, "Kettle offline")
    assert replies == ["technical reply"]
    assert ticket and ticket.startswith("T-")
