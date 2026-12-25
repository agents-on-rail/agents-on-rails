"""Chapter 4 exercise: record whether the human team is open (in UTC, to keep it short)."""

from datetime import datetime, timezone

from google.adk import Event


def check_business_hours(now: datetime | None = None) -> Event:
    """Always: record in state whether the support team is open."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    is_open = now.weekday() < 5 and 9 <= now.hour < 18
    return Event(state={"team_open": is_open})
