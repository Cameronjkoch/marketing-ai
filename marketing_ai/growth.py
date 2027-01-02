"""Ravenmark markets itself: the cloud growth agent hands its drafts in here.

The agent runs on a schedule in the cloud (see growth/AGENT.md). It can't sign in like a
person, so it calls two small endpoints with a secret token (GROWTH_API_TOKEN):

    POST /api/growth/drafts   add drafts to Ravenmark's own review queue
    GET  /api/growth/status   counts the agent learns from (no customer emails or names)

Drafts land on the "ravenmark" business and wait for approval like any other draft.
Approving a one-to-one outreach email schedules it right away, so it's one tap.
GROWTH_AUTO_SEND=1 skips the wait for outreach emails, up to OUTREACH_DAILY_CAP a day.
Social posts always wait, since they're posted by hand.
"""
import hmac
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta

from . import config, mailer, store

CLIENT = os.getenv("GROWTH_CLIENT", "ravenmark")
AGENT = "growth"
KINDS = {"outreach_email", "instagram_post", "instagram_carousel", "instagram_reel", "linkedin_post", "newsletter",
         "blog_post", "note"}
MAX_PER_CALL = 20
MAX_TITLE, MAX_BODY = 200, 20_000
# One-tap sending, uploaded pictures and fact check results. Growth drafts are never fact checked,
# so a caller's claims_checked showed "Fact check passed", and claims that weren't text crashed the drafts page.
APP_ONLY_META = ("auto_schedule", "images", "claims", "claims_checked", "warnings")


def token_ok(header: str) -> bool:
    want = os.getenv("GROWTH_API_TOKEN", "").strip().strip('"').strip("'")
    if want.startswith("GROWTH_API_TOKEN="):  # the whole .env line pasted as the value
        want = want[len("GROWTH_API_TOKEN="):].strip()
    got = header[7:] if header.startswith("Bearer ") else ""
    return len(want) >= 24 and hmac.compare_digest(got.encode(), want.encode())


def auto_send() -> bool:
    return os.getenv("GROWTH_AUTO_SEND", "0") == "1"


def daily_cap() -> int:
    return int(os.getenv("OUTREACH_DAILY_CAP", "10"))


def _clean(d: dict) -> tuple[dict | None, str]:
    if not isinstance(d, dict):
        return None, "each draft must be an object"
    kind, title, body = d.get("kind"), d.get("title"), d.get("body")
    meta = dict(d["meta"]) if isinstance(d.get("meta"), dict) else {}
    # Only the app sets these. A newsletter sent in with auto_schedule true went out a minute after
    # approval to the whole customer list, skipping the step where the owner picks a time.
    for key in APP_ONLY_META:
        meta.pop(key, None)
    if kind not in KINDS:
        return None, f"kind must be one of {sorted(KINDS)}"
    if not isinstance(title, str) or not isinstance(body, str):  # str(None) would send an email reading "None"
        return None, "title and body are required and must be text"
    title, body = title.strip(), body.strip()
    if not title or not body or len(title) > MAX_TITLE or len(body) > MAX_BODY:
        return None, "title and body are required and must be a sensible length"
    if kind == "outreach_email":
        to = mailer.clean_address(meta.get("to", ""))  # "mailto:jane@x.com" copied from a site's email link
        if not mailer.EMAIL_RE.match(to):
            return None, "outreach_email needs meta.to with one valid email address"
        meta["to"] = to
        name = meta.pop("first_name", None)  # blank read "Hi   ," and a number crashed the send, so keep tidy text only
        if isinstance(name, str) and name.strip():
            meta["first_name"] = name.strip()
        meta["auto_schedule"] = True  # approving it sends it, no second step
    return {"kind": kind, "title": title, "body": body, "meta": meta}, ""


def already_contacted(email: str) -> bool:
    """Anyone emailed or queued before is never emailed again by the agent. A sent email that was
    rejected afterwards still counts, since that person already got it."""
    with store.connect() as conn:
        rows = conn.execute("SELECT meta FROM drafts WHERE client = ? AND kind = 'outreach_email'"
                            " AND (status != 'rejected' OR sent_at IS NOT NULL)",
                            (CLIENT,)).fetchall()
    # Addresses saved before 12-17 weren't cleaned ("mailto:Jane@X.com"), so compare them cleaned too.
    # Before, that old draft didn't match "jane@x.com" and the same person could be emailed twice.
    email = mailer.clean_address(email)
    return any(mailer.clean_address(json.loads(r["meta"]).get("to", "")) == email for r in rows)


def sent_today() -> int:
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    with store.connect() as conn:
        # A sent email counts on the day it went out. Before, it counted on the day it was last
        # touched, so saving an edit to yesterday's sent email (Save edits shows on sent emails)
        # used up one of today's sends.
        return conn.execute("SELECT COUNT(*) FROM drafts WHERE client = ? AND kind = 'outreach_email'"
                            " AND (sent_at >= ? OR (status IN ('scheduled', 'sending') AND updated_at >= ?))",
                            (CLIENT, start, start)).fetchone()[0]


def add(drafts: list, run_id: str) -> dict:
    if not isinstance(drafts, list) or not drafts:
        raise ValueError("send {\"drafts\": [...]}")
    if len(drafts) > MAX_PER_CALL:
        raise ValueError(f"at most {MAX_PER_CALL} drafts per call")
    accepted, skipped, seen = [], [], set()
    from . import brand as brands
    try:
        unsub = mailer.unsubscribed(brands.load(CLIENT))
    except FileNotFoundError:
        unsub = set()
    for raw in drafts:
        d, err = _clean(raw)
        if err:
            skipped.append({"title": str((raw or {}).get("title", ""))[:80] if isinstance(raw, dict) else "", "reason": err})
            continue
        if d["kind"] == "outreach_email":
            to = d["meta"]["to"]
            if to in seen or already_contacted(to):  # also catches the same person twice in one call
                skipped.append({"title": d["title"][:80], "reason": "already contacted"})
                continue
            if to in unsub:  # opted out before (say, of the newsletter), so it could never send
                skipped.append({"title": d["title"][:80], "reason": "unsubscribed"})
                continue
            seen.add(to)
        accepted.append(d)
    if not accepted:
        return {"added": 0, "ids": [], "skipped": skipped, "auto_scheduled": 0}
    with store.connect() as conn:
        before = conn.execute("SELECT COALESCE(MAX(id), 0) FROM drafts").fetchone()[0]
    store.add_drafts(CLIENT, AGENT, run_id or "growth", accepted)
    with store.connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM drafts WHERE id > ? AND client = ? AND agent = ? ORDER BY id",
                                          (before, CLIENT, AGENT))]
    auto = 0
    if auto_send():
        for i in ids:
            d = store.get(i)
            if d["kind"] == "outreach_email" and sent_today() < daily_cap() and schedule_outreach(d):
                auto += 1
    return {"added": len(ids), "ids": ids, "skipped": skipped, "auto_scheduled": auto}


def schedule_outreach(d: dict) -> bool:
    """Approve and queue a one-to-one email for the next minute. False if a rule blocks it."""
    from . import brand as brands
    if mailer.blockers(d, brands.load(d["client"])):
        return False
    store.update(d["id"], status="approved")
    store.schedule(d["id"], (datetime.now() + timedelta(minutes=1)).isoformat(timespec="minutes"))
    return True


_ANY_EMAIL = re.compile(r"[^@\s,;:<>()\[\]\"']+@[^@\s,;:<>()\[\]\"']+")


def _send_error(send_log) -> str:
    """Why a send failed, saved by the scheduler on a draft it put back to approved. Before, the
    reason was only on the dashboard, so the agent could only report "stuck". Mail server errors
    often quote the recipient ("550 <joe@x.com> rejected"), so any address is replaced."""
    try:
        log = json.loads(send_log or "{}")
    except (TypeError, ValueError):
        return ""
    if not isinstance(log, dict):
        return ""
    err = log.get("error")
    failed = log.get("failed")
    if (not isinstance(err, str) or not err.strip()) and isinstance(failed, list) and failed:
        # The mail service refused some or all recipients. The draft is still marked sent (posted),
        # so before, a refused outreach email looked delivered in the status and the agent's logs.
        sent = log.get("sent", 0)
        err = f"{len(failed)} of {sent + len(failed)} didn't go through. {failed[0]}"
    if not isinstance(err, str) or not err.strip():
        return ""
    return _ANY_EMAIL.sub("[address]", " ".join(str(err).split()))[:300]


def status() -> dict:
    """What the agent needs to learn from. Counts only, plus its own drafts' titles and outcomes."""
    week_ago = (datetime.now() - timedelta(days=7)).isoformat(timespec="seconds")
    with store.connect() as conn:
        mine = []
        for r in conn.execute("SELECT id, kind, title, status, created_at, sent_at, send_log FROM drafts"
                              " WHERE client = ? AND agent = ? ORDER BY id DESC LIMIT 60", (CLIENT, AGENT)):
            d = dict(r)
            log = d.pop("send_log")
            err = _send_error(log) if (d["status"] == "approved" and not d["sent_at"]) or d["status"] == "posted" else ""
            if err:
                d["send_error"] = err
            mine.append(d)
        # A failed send goes back to approved and is never retried. recent_drafts only holds the
        # last 60, so an older failure (id 122 on 12-13) dropped out of sight. List every one.
        failed_sends = []
        for r in conn.execute("SELECT id, kind, title, updated_at, send_log FROM drafts WHERE client = ? AND agent = ?"
                              " AND status = 'approved' AND sent_at IS NULL ORDER BY id", (CLIENT, AGENT)):
            err = _send_error(r["send_log"])
            if err:
                failed_sends.append({"id": r["id"], "kind": r["kind"], "title": r["title"],
                                     "since": r["updated_at"], "send_error": err})
        # Sent, but the mail service refused it (log["failed"]). Listed too, so it isn't counted as delivered.
        for r in conn.execute("SELECT id, kind, title, sent_at, send_log FROM drafts WHERE client = ? AND agent = ?"
                              " AND status = 'posted' AND send_log LIKE '%\"failed\": [\"%' ORDER BY id",
                              (CLIENT, AGENT)):
            err = _send_error(r["send_log"])
            if err:
                failed_sends.append({"id": r["id"], "kind": r["kind"], "title": r["title"],
                                     "since": r["sent_at"], "send_error": err})
        counts = {r[0]: r[1] for r in conn.execute(
            "SELECT status, COUNT(*) FROM drafts WHERE client = ? AND agent = ? GROUP BY status", (CLIENT, AGENT))}

        def count(sql: str, *args) -> int | None:
            try:
                return conn.execute(sql, args).fetchone()[0]
            except sqlite3.OperationalError:  # table not made yet on a fresh disk
                return None
        funnel = {
            "free_checks_7d": count("SELECT COUNT(*) FROM free_checks WHERE created_at >= ?", week_ago),
            "free_check_emails_7d": count("SELECT COUNT(*) FROM free_checks WHERE email IS NOT NULL AND created_at >= ?", week_ago),
            "free_checks_total": count("SELECT COUNT(*) FROM free_checks"),
            "signups_total": count("SELECT COUNT(*) FROM users"),
            "signups_7d": count("SELECT COUNT(*) FROM users WHERE created_at >= ?", week_ago),
            "paying_or_trialing": count("SELECT COUNT(*) FROM users WHERE subscription_status IN ('active', 'trialing')"),
        }
    from . import brand as brands
    try:
        b = brands.load(CLIENT)
        email_blockers = mailer.blockers({"kind": "outreach_email", "title": "", "body": "", "meta": {"to": "x@example.com"}}, b)
    except FileNotFoundError:
        email_blockers = [f"No business called {CLIENT} yet."]
    return {"client": CLIENT, "auto_send": auto_send(), "outreach_daily_cap": daily_cap(),
            "outreach_sent_today": sent_today(), "drafts_by_status": counts, "recent_drafts": mine,
            "failed_sends": failed_sends, "funnel": funnel, "email_blockers": email_blockers, "dry_run": mailer.smtp_settings()["dry_run"],
            "at": datetime.now().isoformat(timespec="seconds")}
