"""SQLite store for drafts and their review status."""
import json
import sqlite3
from datetime import datetime

from . import config

STATUSES = ("pending", "approved", "rejected", "posted")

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
    return conn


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
    return [dict(r, meta=json.loads(r["meta"])) for r in rows]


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
    with connect() as conn:
        rows = conn.execute("SELECT * FROM runs ORDER BY created_at DESC LIMIT 200").fetchall()
    runs = [dict(r, failures=json.loads(r["failures"]), usage=json.loads(r["usage"])) for r in rows]
    if client:
        runs = [r for r in runs if client in r["clients"].split(",")]
    return runs[:limit]


def update(draft_id: int, *, status: str | None = None, body: str | None = None, title: str | None = None):
    if status and status not in STATUSES:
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
