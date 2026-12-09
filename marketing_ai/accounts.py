"""User accounts, email sign-in links, and who owns which business.

Sign-in has no passwords. A person types their email, we send a one-time link that
works for 15 minutes, and opening it signs them in. Only a hash of each link is
stored, so a leaked database can't be used to sign in.

Admins (ADMIN_EMAILS, comma separated) see every business. Everyone else sees only
the businesses they own.
"""
import hashlib
import os
import secrets
import sqlite3
from datetime import datetime, timedelta

from . import config

LINK_MINUTES = 15
ACTIVE_STATUSES = ("trialing", "active", "past_due", "comped")  # past_due keeps access while Stripe retries the card.
# comped = free access an admin gave by hand (test accounts), no Stripe involved.

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_login_at TEXT,
    stripe_customer_id TEXT,
    subscription_id TEXT,
    subscription_status TEXT NOT NULL DEFAULT '',
    plan TEXT NOT NULL DEFAULT '',
    current_period_end TEXT,
    trial_end TEXT,
    cancel_at_period_end INTEGER NOT NULL DEFAULT 0,
    had_trial INTEGER NOT NULL DEFAULT 0,
    password_hash TEXT,
    email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_users_customer ON users(stripe_customer_id);
CREATE TABLE IF NOT EXISTS login_tokens (
    token_hash TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS client_owners (
    slug TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_owner_user ON client_owners(user_id);
"""


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    if "password_hash" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")  # accounts made before passwords
    if "email_verified" not in cols:  # everyone before this signed in by email link, so they're verified
        conn.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1")
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def admin_emails() -> set[str]:
    return {normalize_email(e) for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}


def is_admin(user: dict | None) -> bool:
    return bool(user) and user["email"] in admin_emails()


# ---------- Users ----------

def get_user(user_id: int) -> dict | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(r) if r else None


def get_by_email(email: str) -> dict | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM users WHERE email = ?", (normalize_email(email),)).fetchone()
    return dict(r) if r else None


def get_by_customer(customer_id: str) -> dict | None:
    if not customer_id:
        return None
    with connect() as conn:
        r = conn.execute("SELECT * FROM users WHERE stripe_customer_id = ?", (customer_id,)).fetchone()
    return dict(r) if r else None


def get_or_create(email: str) -> dict:
    """Used when someone opens an emailed link, which proves they own the address."""
    email = normalize_email(email)
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO users (email, created_at) VALUES (?, ?)", (email, _now()))
        conn.execute("UPDATE users SET last_login_at = ?, email_verified = 1 WHERE email = ?", (_now(), email))
    return get_by_email(email)


def create_unverified(email: str, pw: str) -> dict | None:
    """Sign-up. Returns None if the email already has an account."""
    from werkzeug.security import generate_password_hash
    email = normalize_email(email)
    with connect() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO users (email, created_at, password_hash, email_verified) VALUES (?, ?, ?, 0)",
                           (email, _now(), generate_password_hash(pw)))
        if cur.rowcount != 1:
            return None
    return get_by_email(email)


def touch_login(user_id: int):
    with connect() as conn:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (_now(), user_id))


def update_user(user_id: int, **fields):
    allowed = {"stripe_customer_id", "subscription_id", "subscription_status", "plan", "current_period_end",
               "trial_end", "cancel_at_period_end", "had_trial", "email_verified"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    with connect() as conn:
        conn.execute(f"UPDATE users SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                     (*fields.values(), user_id))


def has_access(user: dict | None) -> bool:
    """Can this person use the paid parts of the app right now?"""
    return is_admin(user) or (bool(user) and user["subscription_status"] in ACTIVE_STATUSES)


# ---------- Passwords (optional, the email link always works too) ----------
MIN_PASSWORD = 10


def password_problem(pw: str) -> str:
    """Why this password can't be used, or "" if it's fine."""
    if len(pw or "") < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters."
    if len(pw) > 200:
        return "That password is too long."
    return ""


def set_password(user_id: int, pw: str):
    from werkzeug.security import generate_password_hash
    with connect() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(pw), user_id))


def check_password(email: str, pw: str) -> dict | None:
    """The user if the password matches. Takes the same time whether or not the email exists."""
    from werkzeug.security import check_password_hash, generate_password_hash
    user = get_by_email(email)
    stored = user["password_hash"] if user and user.get("password_hash") else None
    global _DUMMY
    if not stored:
        _DUMMY = _DUMMY or generate_password_hash("not-a-real-password")
        check_password_hash(_DUMMY, pw or "")
        return None
    return user if check_password_hash(stored, pw or "") else None


_DUMMY = ""


# ---------- Sign-in links ----------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def recent_link_count(email: str, minutes: int = 15) -> int:
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM login_tokens WHERE email = ? AND created_at >= ?",
                            (normalize_email(email), since)).fetchone()[0]


def make_link_token(email: str) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now()
    with connect() as conn:
        conn.execute("DELETE FROM login_tokens WHERE expires_at < ?", ((now - timedelta(days=1)).isoformat(timespec="seconds"),))
        conn.execute("INSERT INTO login_tokens (token_hash, email, created_at, expires_at) VALUES (?, ?, ?, ?)",
                     (_hash(token), normalize_email(email), now.isoformat(timespec="seconds"),
                      (now + timedelta(minutes=LINK_MINUTES)).isoformat(timespec="seconds")))
    return token


def peek_token(token: str) -> str | None:
    """The email a still-valid link belongs to, without using it up."""
    with connect() as conn:
        r = conn.execute("SELECT email FROM login_tokens WHERE token_hash = ? AND used_at IS NULL AND expires_at >= ?",
                         (_hash(token or ""), _now())).fetchone()
    return r["email"] if r else None


def use_token(token: str) -> str | None:
    """Spend a link. Returns its email, or None if it's unknown, expired or already used."""
    with connect() as conn:
        cur = conn.execute("UPDATE login_tokens SET used_at = ? WHERE token_hash = ? AND used_at IS NULL AND expires_at >= ?",
                           (_now(), _hash(token or ""), _now()))
        if cur.rowcount != 1:
            return None
        return conn.execute("SELECT email FROM login_tokens WHERE token_hash = ?", (_hash(token),)).fetchone()["email"]


# ---------- Ownership ----------

def set_owner(slug: str, user_id: int):
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO client_owners (slug, user_id, created_at) VALUES (?, ?, ?)", (slug, user_id, _now()))


def owner_of(slug: str) -> int | None:
    with connect() as conn:
        r = conn.execute("SELECT user_id FROM client_owners WHERE slug = ?", (slug,)).fetchone()
    return r["user_id"] if r else None


def owned_slugs(user_id: int) -> list[str]:
    with connect() as conn:
        return [r["slug"] for r in conn.execute("SELECT slug FROM client_owners WHERE user_id = ? ORDER BY created_at", (user_id,))]


def comped_users() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM users WHERE subscription_status = 'comped' ORDER BY id DESC")]


def all_owned_slugs() -> set[str]:
    with connect() as conn:
        return {r["slug"] for r in conn.execute("SELECT slug FROM client_owners")}
