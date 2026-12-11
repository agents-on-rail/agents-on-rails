from datetime import datetime, timezone

from exercises.ch04.business_hours import check_business_hours


def test_open_on_a_weekday_morning():
    event = check_business_hours("hi", now=datetime(2026, 12, 7, 10, tzinfo=timezone.utc))
    assert event.actions.state_delta["team_open"] is True


def test_closed_on_sunday():
    event = check_business_hours("hi", now=datetime(2026, 12, 6, 10, tzinfo=timezone.utc))
    assert event.actions.state_delta["team_open"] is False
