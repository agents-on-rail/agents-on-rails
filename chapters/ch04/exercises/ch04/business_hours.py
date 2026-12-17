"""Chapter 4 exercise: record whether the human team is open (in UTC, to keep it short)."""

from datetime import datetime, timezone

from google.adk import Event


def check_business_hours(node_input, now: datetime | None = None) -> Event:
    """Always: note in state whether the support team is open, then pass the message on."""
    now = now or datetime.now(timezone.utc)
    is_open = now.weekday() < 5 and 9 <= now.hour < 18
    return Event(output=node_input, state={"team_open": is_open})
