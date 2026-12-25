"""The ticket log: every customer message ends as a ticket (faked in memory)."""

from __future__ import annotations

from datetime import UTC, datetime

TICKETS: list[dict] = []
_last_number = 0


def create_ticket(
    customer: str | None,
    order_id: str | None,
    summary: str,
    request: str = "",
    taken: list[str] | None = None,
) -> dict:
    """Record a ticket and return it, with a new ID (T-0001, T-0002, ...).

    The log lives in memory, so it starts again when the program restarts; ADK Web,
    though, keeps sessions, and with them each customer's open tickets. `taken` is the
    IDs the customer already holds: numbering continues after the highest of them, so
    no customer is given the same ticket ID twice.
    """
    global _last_number
    held = [int(t[2:]) for t in taken or [] if t.startswith("T-") and t[2:].isdigit()]
    _last_number = max([_last_number, *held]) + 1
    ticket = {
        "ticket_id": f"T-{_last_number:04d}",
        "customer": customer or "unknown",
        "order_id": order_id,
        "request": request[:500],
        "summary": summary[:500],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    TICKETS.append(ticket)
    return ticket
