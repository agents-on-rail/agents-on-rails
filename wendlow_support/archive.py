"""Filing conversations in memory (Chapter 8), and keeping copies of tickets (Chapter 9)."""

from __future__ import annotations

import asyncio
import logging

from google.adk import Context
from google.genai import types

from services import customers

WAIT_SECONDS = 5  # how long a reply's last step may wait for memory, or for storage
log = logging.getLogger(__name__)


# [start:file-in-memory]
async def file_in_memory(ctx: Context) -> None:
    """File this conversation in the customer's memory. Never stop the run."""
    if customers.get_account(ctx.user_id) is None:
        return  # visitors with no account would all share one memory
    try:
        await asyncio.wait_for(ctx.add_session_to_memory(), WAIT_SECONDS)
    except Exception as problem:  # the ticket matters more: note it, and carry on
        log.warning("conversation not filed in memory: %r", problem)


# [end:file-in-memory]


def ticket_text(ticket: dict) -> str:
    """A plain-text copy of a ticket, kept with the session as an artifact."""
    return "\n".join(f"{k}: {v}" for k, v in ticket.items())


# [start:save-ticket]
async def save_ticket_copy(ctx: Context, ticket: dict) -> None:
    """Keep a copy of the ticket with the conversation. Never stop the run."""
    text = ticket_text(ticket).encode()
    copy = types.Part.from_bytes(data=text, mime_type="text/plain")
    try:
        saving = ctx.save_artifact(f"{ticket['ticket_id']}.txt", copy)
        await asyncio.wait_for(saving, WAIT_SECONDS)
    except Exception as problem:  # the ticket itself is already logged
        log.warning("no copy of ticket %s: %r", ticket["ticket_id"], problem)


# [end:save-ticket]
