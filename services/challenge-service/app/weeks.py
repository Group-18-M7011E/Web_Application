"""A challenge week runs from Monday 00:00 UTC to the next Monday 00:00 UTC."""
from datetime import date, datetime, time, timedelta, timezone


def week_start(day: date) -> date:
    """The Monday of the week that contains `day`."""
    return day - timedelta(days=day.weekday())


def week_bounds(day: date) -> tuple[datetime, datetime]:
    """Start (inclusive) and end (exclusive) of the week that contains `day`, as UTC timestamps."""
    start = datetime.combine(week_start(day), time.min, tzinfo=timezone.utc)
    return start, start + timedelta(days=7)


def is_monday(day: date) -> bool:
    return day.weekday() == 0
