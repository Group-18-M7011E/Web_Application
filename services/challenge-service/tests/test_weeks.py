from datetime import date, datetime, timezone
import uuid

from app.extensions import db
from app.models import are_friends
from app.weeks import is_monday, week_bounds, week_start


def test_week_start_of_sunday_is_previous_monday():
    assert week_start(date(2026, 12, 6)) == date(2026, 11, 30)


def test_week_start_of_monday_is_same_day():
    assert week_start(date(2026, 11, 30)) == date(2026, 11, 30)


def test_week_bounds_are_utc_monday_to_monday():
    start, end = week_bounds(date(2026, 12, 2))

    assert start == datetime(2026, 11, 30, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 7, tzinfo=timezone.utc)


def test_is_monday():
    assert is_monday(date(2026, 11, 30))
    assert not is_monday(date(2026, 12, 1))


def test_are_friends_works_in_both_directions(app, seed_friends):
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    seed_friends(a, b)

    with app.app_context():
        assert are_friends(a, b)
        assert are_friends(b, a)
        assert not are_friends(a, c)
