"""SQLite store for drafts and their review status."""
import json
import sqlite3
from datetime import datetime

from . import config

STATUSES = ("pending", "approved", "scheduled", "posted", "rejected")
# "sending" is only held for the seconds an email is going out, so a send can't run twice.
_ALL_STATUSES = STATUSES + ("sending",)
_NEW_COLUMNS = {"scheduled_for": "TEXT", "sent_at": "TEXT", "send_log": "TEXT NOT NULL DEFAULT '{}'"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client TEXT NOT NULL,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    meta TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_drafts_client ON drafts(client, status);
CREATE TABLE IF NOT EXISTS geo_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client TEXT NOT NULL,
    score INTEGER NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    clients TEXT NOT NULL,
    agents TEXT NOT NULL,
    drafts INTEGER NOT NULL,
    failures TEXT NOT NULL,
    cost_usd REAL NOT NULL,
    usage TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    have = {r["name"] for r in conn.execute("PRAGMA table_info(drafts)")}
    for col, kind in _NEW_COLUMNS.items():  # upgrade databases made before scheduling existed
        if col not in have:
            conn.execute(f"ALTER TABLE drafts ADD COLUMN {col} {kind}")
    return conn


def _row(r) -> dict:
    return dict(r, meta=json.loads(r["meta"]), send_log=json.loads(r["send_log"] or "{}"))


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def add_drafts(client: str, agent: str, run_id: str, drafts: list[dict]) -> int:
    with connect() as conn:
        for d in drafts:
            conn.execute(
                "INSERT INTO drafts (client, agent, kind, title, body, meta, run_id, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (client, agent, d["kind"], d["title"], d["body"],
                 json.dumps(d.get("meta", {})), run_id, _now(), _now()),
            )
    return len(drafts)


def list_drafts(client: str | None = None, agent: str | None = None, status: str | None = None) -> list[dict]:
    query, args = "SELECT * FROM drafts WHERE 1=1", []
    for col, val in (("client", client), ("agent", agent), ("status", status)):
        if val:
            query += f" AND {col} = ?"
            args.append(val)
    query += " ORDER BY created_at DESC, id"
    with connect() as conn:
        rows = conn.execute(query, args).fetchall()
    return [_row(r) for r in rows]


def get(draft_id: int) -> dict | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
    return _row(r) if r else None


def add_geo_snapshot(client: str, result: dict):
    with connect() as conn:
        conn.execute("INSERT INTO geo_snapshots (client, score, detail, created_at) VALUES (?, ?, ?, ?)",
                     (client, result["score"], json.dumps(result), _now()))


def geo_history(client: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM geo_snapshots WHERE client = ? ORDER BY id", (client,)).fetchall()
    return [dict(r, detail=json.loads(r["detail"])) for r in rows]


def add_run(run_id: str, clients: list[str], agents: list[str], drafts: int, failures: list[str], usage: dict):
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO runs (run_id, clients, agents, drafts, failures, cost_usd, usage, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, ",".join(clients), ",".join(agents), drafts, json.dumps(failures),
             usage["cost_usd"], json.dumps(usage), _now()))


def list_runs(client: str | None = None, limit: int = 10) -> list[dict]:
    # Filter by client in SQL. Before, only the newest 200 runs of ALL clients were read and
    # then filtered, so once others had 200 newer runs a client looked like it never ran:
    # the once-a-week limit on new batches stopped applying and autopilot skipped it.
    query, args = "SELECT * FROM runs", []
    if client:
        query += " WHERE instr(',' || clients || ',', ?) > 0"  # exact name, same as split(",")
        args.append(f",{client},")
    query += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(int(limit), 0))
    with connect() as conn:
        rows = conn.execute(query, args).fetchall()
    return [dict(r, failures=json.loads(r["failures"]), usage=json.loads(r["usage"])) for r in rows]


def update(draft_id: int, *, status: str | None = None, body: str | None = None, title: str | None = None):
    if status and status not in _ALL_STATUSES:
        raise ValueError(f"Unknown status {status}")
    sets, args = [], []
    for col, val in (("status", status), ("body", body), ("title", title)):
        if val is not None:
            sets.append(f"{col} = ?")
            args.append(val)
    if not sets:
        return
    sets.append("updated_at = ?")
    args += [_now(), draft_id]
    with connect() as conn:
        conn.execute(f"UPDATE drafts SET {', '.join(sets)} WHERE id = ?", args)


def set_meta(draft_id: int, **changes):
    """Change keys in a draft's meta in one transaction, keeping the rest."""
    with connect() as conn:
        r = conn.execute("SELECT meta FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if not r:
            return
        meta = json.loads(r["meta"])
        meta.update(changes)
        conn.execute("UPDATE drafts SET meta = ?, updated_at = ? WHERE id = ?", (json.dumps(meta), _now(), draft_id))


# ---------- Scheduling ----------

def schedule(draft_id: int, when: str):
    """Queue an approved draft. `when` is local time, ISO format."""
    with connect() as conn:
        conn.execute("UPDATE drafts SET status = 'scheduled', scheduled_for = ?, send_log = '{}', updated_at = ?"
                     " WHERE id = ? AND status IN ('approved', 'scheduled')", (when, _now(), draft_id))


def unschedule(draft_id: int, status: str = "approved", log: dict | None = None):
    with connect() as conn:
        conn.execute("UPDATE drafts SET status = ?, scheduled_for = NULL, send_log = ?, updated_at = ? WHERE id = ?",
                     (status, json.dumps(log or {}), _now(), draft_id))


def list_scheduled() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM drafts WHERE status IN ('scheduled', 'sending')"
                            " ORDER BY scheduled_for, id").fetchall()
    return [_row(r) for r in rows]


def list_sent(limit: int = 20, clients: list[str] | None = None) -> list[dict]:
    # Filter by client in SQL. Before, the Calendar page read the newest 50 sends of ALL clients and
    # then kept the owner's, so the growth agent's own outreach (about 10 a day, same table) pushed an
    # owner's sent emails and posts off their page within a few days.
    query, args = "SELECT * FROM drafts WHERE sent_at IS NOT NULL", []
    if clients is not None:
        query += f" AND client IN ({','.join('?' * len(clients))})" if clients else " AND 0"
        args += list(clients)
    query += " ORDER BY sent_at DESC LIMIT ?"
    args.append(max(int(limit), 0))
    with connect() as conn:
        rows = conn.execute(query, args).fetchall()
    return [_row(r) for r in rows]


def claim_for_send(draft_id: int) -> bool:
    """Atomically move scheduled -> sending. Returns False if someone else got it first."""
    with connect() as conn:
        cur = conn.execute("UPDATE drafts SET status = 'sending', updated_at = ? WHERE id = ? AND status = 'scheduled'",
                           (_now(), draft_id))
        return cur.rowcount == 1


def finish_send(draft_id: int, log: dict):
    with connect() as conn:
        conn.execute("UPDATE drafts SET status = 'posted', sent_at = ?, send_log = ?, updated_at = ? WHERE id = ?",
                     (_now(), json.dumps(log), _now(), draft_id))


def mark_posted(draft_id: int):
    with connect() as conn:
        conn.execute("UPDATE drafts SET status = 'posted', sent_at = COALESCE(sent_at, ?), updated_at = ? WHERE id = ?",
                     (_now(), _now(), draft_id))
