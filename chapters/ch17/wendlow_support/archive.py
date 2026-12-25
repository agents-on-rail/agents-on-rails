"""Filing conversations in memory, so that later ones can find them (Chapter 8)."""

from __future__ import annotations

import asyncio
import logging

from google.adk import Context

from services import customers

WAIT_SECONDS = 5  # how long a reply's last step may wait for the memory service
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
