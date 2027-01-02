"""Weekly tracking schedule: changing it must never start a paid check on its own."""
from datetime import datetime

import pytest

from marketing_ai import config, tracking
from marketing_ai.brand import Brand


@pytest.fixture
def brand(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CLIENTS_DIR", tmp_path / "clients")
    return Brand("shop", {"name": "Shop", "website": "https://shop.example", "geo_queries": ["best shop?"]})


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = Clock(datetime(2026, 12, 15, 10, 0))  # a Tuesday, 10 AM

    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return c.now
    monkeypatch.setattr(tracking, "datetime", FakeDatetime)
    return c


def test_turning_on_waits_for_next_slot(brand, clock):
    tracking.update_from_form(brand, {"enabled": "1", "weekday": "0", "hour": "8"})
    assert not tracking.is_due(brand, clock.now)


def test_moving_the_day_to_one_already_past_this_week_does_not_check_now(brand, clock):
    # Checked Monday 8 AM as planned. On Tuesday 10 AM the owner moves it to Tuesday 9 AM.
    tracking.save(brand, enabled=True, weekday=0, hour=8, last_attempt="2026-12-14T08:00:05")
    assert not tracking.is_due(brand, clock.now)
    s = tracking.update_from_form(brand, {"enabled": "1", "weekday": "1", "hour": "9"})
    assert not tracking.is_due(brand, clock.now)  # before, it ran a second paid check right away
    assert tracking.next_slot(s, clock.now) == datetime(2026, 12, 22, 9, 0)


def test_moving_the_hour_later_today_still_runs_today(brand, clock):
    tracking.save(brand, enabled=True, weekday=0, hour=8, last_attempt="2026-12-14T08:00:05")
    tracking.update_from_form(brand, {"enabled": "1", "weekday": "1", "hour": "11"})
    clock.now = datetime(2026, 12, 15, 11, 1)
    assert tracking.is_due(brand, clock.now)


def test_a_check_already_due_is_not_skipped_by_a_reschedule(brand, clock):
    # Server was down Monday, so Monday's check is still owed when the owner changes the hour.
    tracking.save(brand, enabled=True, weekday=0, hour=8, last_attempt="2026-12-07T08:00:05")
    assert tracking.is_due(brand, clock.now)
    tracking.update_from_form(brand, {"enabled": "1", "weekday": "0", "hour": "9"})
    assert tracking.is_due(brand, clock.now)


def test_same_schedule_saved_again_changes_nothing(brand, clock):
    tracking.save(brand, enabled=True, weekday=0, hour=8, last_attempt="2026-12-07T08:00:05")
    tracking.update_from_form(brand, {"enabled": "1", "weekday": "0", "hour": "8"})
    assert tracking.settings(brand)["last_attempt"] == "2026-12-07T08:00:05"


def test_failed_check_keeps_its_time_apart_and_shows_the_year(brand, clock, monkeypatch):
    from marketing_ai import dashboard, geo

    def boom(*a, **k):
        raise RuntimeError("AI service timed out.")
    monkeypatch.setattr(geo, "measure", boom)
    clock.now = datetime(2026, 12, 31, 14, 41, 7)
    with pytest.raises(RuntimeError):
        tracking.run_check(brand, "weekly")
    s = tracking.settings(brand)
    # Before, the time was baked into the message as "Dec 31 02:41 PM: ...", with no year.
    assert s["last_error"] == "AI service timed out."
    assert s["last_error_at"] == "2026-12-31T14:41:07"
    this_year = datetime.now().year
    shown = dashboard._track_error(s)
    if this_year != 2026:
        assert shown == "Thu, Dec 31, 2026 at 2:41 PM: AI service timed out."
    same = dict(s, last_error_at=f"{this_year}-03-05T09:05:00")
    assert dashboard._track_error(same).endswith(", Mar 5 at 9:05 AM: AI service timed out.")
    assert str(this_year) not in dashboard._track_error(same)
    # Older saves have the time inside the message and show as saved.
    assert dashboard._track_error({"last_error": "Dec 28 08:00 AM: boom", "last_error_at": ""}) == "Dec 28 08:00 AM: boom"
    assert dashboard._track_error({"last_error": "", "last_error_at": ""}) == ""

    monkeypatch.setattr(geo, "measure", lambda *a, **k: {"score": 50})
    tracking.run_check(brand, "weekly")
    s = tracking.settings(brand)
    assert s["last_error"] == "" and s["last_error_at"] == ""


def test_a_bad_or_missing_day_or_hour_keeps_the_old_setting(brand, clock):
    # The page uses dropdowns, but an edited or stale form used to crash with a server error.
    tracking.save(brand, enabled=True, weekday=2, hour=14, last_attempt="2026-12-14T08:00:05")
    s = tracking.update_from_form(brand, {"enabled": "1", "weekday": "Mon", "hour": ""})
    assert (s["weekday"], s["hour"]) == (2, 14)
    s = tracking.update_from_form(brand, {"enabled": "1"})
    assert (s["weekday"], s["hour"]) == (2, 14)
    s = tracking.update_from_form(brand, {"enabled": "1", "weekday": " 4 ", "hour": "99"})
    assert (s["weekday"], s["hour"]) == (4, 23)
