"""The ticket log: every support conversation ends as a ticket (faked in memory)."""

from __future__ import annotations

from datetime import UTC, datetime

TICKETS: list[dict] = []


def create_ticket(customer: str | None, order_id: str | None, summary: str) -> dict:
    """Record a ticket and return it, with its new ID (T-0001, T-0002, ...)."""
    ticket = {
        "ticket_id": f"T-{len(TICKETS) + 1:04d}",
        "customer": customer or "unknown",
        "order_id": order_id,
        "summary": summary[:500],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    TICKETS.append(ticket)
    return ticket
