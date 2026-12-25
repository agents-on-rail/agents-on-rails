from datetime import datetime, timedelta, timezone

from exercises.ch04.business_hours import check_business_hours


def test_open_on_a_weekday_morning():
    event = check_business_hours(now=datetime(2026, 12, 7, 10, tzinfo=timezone.utc))
    assert event.actions.state_delta["team_open"] is True


def test_closed_on_sunday():
    event = check_business_hours(now=datetime(2026, 12, 6, 10, tzinfo=timezone.utc))
    assert event.actions.state_delta["team_open"] is False


def test_a_time_in_another_zone_is_turned_into_utc():
    new_york = timezone(timedelta(hours=-5))
    event = check_business_hours(now=datetime(2026, 12, 7, 14, tzinfo=new_york))  # 19:00 UTC
    assert event.actions.state_delta["team_open"] is False
