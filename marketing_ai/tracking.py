"""Weekly GEO tracking: re-ask each client's buyer questions on a set day and hour.

Off by default for every client, since each check costs money. Turning it on starts
with the NEXT scheduled slot, never an immediate charge. A check that fails waits for
the following week (or a manual "Check now"), so a broken setting can't spend in a loop.
Times are the server's local time. On Render, set TZ=America/Chicago.
"""
import json
from datetime import datetime, timedelta

from . import geo, store
from .brand import Brand

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DEFAULTS = {"enabled": False, "weekday": 0, "hour": 8, "last_attempt": "", "last_error": "",
            "last_error_at": ""}
COST_PER_ANSWER_FALLBACK = 0.10  # observed on real runs, used until a client has its own history


def _path(brand: Brand):
    return brand.folder / "tracking.json"


def settings(brand: Brand) -> dict:
    p = _path(brand)
    saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {**DEFAULTS, **saved}


def save(brand: Brand, **changes) -> dict:
    s = {**settings(brand), **changes}
    brand.folder.mkdir(parents=True, exist_ok=True)
    _path(brand).write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s


def _form_int(form, key: str, old: int, top: int) -> int:
    """A dropdown value from the form, kept in 0..top. A missing or non-number value (an edited
    or stale form) keeps the old setting. Before, int("") or int("Mon") crashed the page."""
    try:
        return min(max(int(str(form.get(key, "")).strip()), 0), top)
    except (TypeError, ValueError):
        return old


def update_from_form(brand: Brand, form) -> dict:
    was = settings(brand)
    was_on, owed = was["enabled"], is_due(brand)
    weekday = _form_int(form, "weekday", was["weekday"], 6)
    hour = _form_int(form, "hour", was["hour"], 23)
    enabled = bool(form.get("enabled"))
    changes = {"enabled": enabled, "weekday": weekday, "hour": hour}
    now = datetime.now().isoformat(timespec="seconds")
    if enabled and not was_on:  # start fresh: first check is the next slot, not right now
        changes.update(last_attempt=now, last_error="", last_error_at="")
    elif enabled and not owed and (weekday, hour) != (was["weekday"], was["hour"]):
        # Moving the day or hour also waits for the next slot. Before, moving Monday 8 AM to
        # Tuesday 9 AM on a Tuesday at 10 AM read the new slot as missed and ran a second paid
        # check right away. A check already owed (say the server was down) still runs.
        changes.update(last_attempt=now)
    return save(brand, **changes)


def last_slot(weekday: int, hour: int, now: datetime) -> datetime:
    """The most recent weekday+hour at or before now."""
    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0) - timedelta(days=(now.weekday() - weekday) % 7)
    return slot if slot <= now else slot - timedelta(days=7)


def next_slot(s: dict, now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    return last_slot(s["weekday"], s["hour"], now) + timedelta(days=7)


def is_due(brand: Brand, now: datetime | None = None) -> bool:
    s, now = settings(brand), now or datetime.now()
    if not s["enabled"] or not brand.get("geo_queries"):
        return False
    slot = last_slot(s["weekday"], s["hour"], now)
    return not s["last_attempt"] or datetime.fromisoformat(s["last_attempt"]) < slot


def estimate(brand: Brand) -> float:
    """Expected cost of one check, from this client's own past checks when we have them."""
    answers_now = len(brand.get("geo_queries") or []) * len(geo.active_platforms())
    for h in reversed(store.geo_history(brand.slug)):
        d = h["detail"]
        if d.get("cost_usd") and d.get("answers") and d.get("source") in ("weekly", "manual"):
            return round(d["cost_usd"] / len(d["answers"]) * answers_now, 2)
    return round(answers_now * COST_PER_ANSWER_FALLBACK, 2)


def run_check(brand: Brand, source: str) -> dict:
    """Measure now and record the attempt either way."""
    save(brand, last_attempt=datetime.now().isoformat(timespec="seconds"))
    try:
        result = geo.measure(brand, source=source)
    except Exception as e:
        # The time is kept on its own and shown in plain words by the page. Before, it was written
        # into the message as "Dec 31 02:41 PM", so from Jan 1 last year's failure read as this year's.
        save(brand, last_error=str(e), last_error_at=datetime.now().isoformat(timespec="seconds"))
        raise
    save(brand, last_error="", last_error_at="")
    return result
