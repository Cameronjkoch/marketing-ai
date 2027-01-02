"""Review dashboard. Nothing gets published until a human approves it here.

    python serve.py   ->  http://127.0.0.1:5000
"""
import csv
import hmac
import json
from html import escape
import io
import os
import re
import threading
import time
import traceback
import uuid
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import urlparse

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, send_file, session, url_for

from . import brand as brands
from . import onboard as onboarding
from . import accounts, billing, blanks, config, geo, growth, images, llm, mailer, store, tracking, voice
from . import check as site_check
from . import free_check, site_audit
from .agents import AGENTS
from .run import run_agents

if config.PRODUCTION and (not config.SECRET_KEY or not (accounts.admin_emails() or len(config.APP_PASSWORD) >= 12)):
    raise SystemExit("Refusing to start in production without SECRET_KEY, and ADMIN_EMAILS or a 12+ character "
                     "APP_PASSWORD. Otherwise nobody could manage the app, or anyone could.")
config.seed_storage()

app = Flask(__name__)
if config.PRODUCTION:  # behind Render's proxy: trust exactly one hop for the client IP and https
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.secret_key = config.SECRET_KEY or os.urandom(24)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=config.PRODUCTION, PERMANENT_SESSION_LIFETIME=timedelta(days=30),
                  MAX_CONTENT_LENGTH=25 * 1024 * 1024)  # one request; each image is also capped at 10 MB

# ---------- Accounts and access ----------
# Each customer signs in with an emailed link and sees only their own business. Admins
# (ADMIN_EMAILS, or anyone who signs in with APP_PASSWORD) see everything.
_failed: dict[str, list[float]] = {}  # ip -> recent failed password attempts
_scheduler_lock = threading.Lock()
_link_ips: dict[str, list[float]] = {}  # ip -> recent sign-in link requests
_pw_ips: dict[str, list[float]] = {}  # ip -> recent wrong passwords
_pw_failed: dict[str, list[float]] = {}  # email -> recent wrong passwords
_free_ips: dict[str, list[float]] = {}  # ip -> recent free website checks (the no-AI part)

PUBLIC_ENDPOINTS = {"login", "login_verify", "signup", "forgot", "healthz", "robots_txt", "static", "stripe_webhook", "unsubscribe",
                    "free_check_page", "free_check_view", "free_check_email",
                    "growth_add_drafts", "growth_status"}  # these check their own secret token
NO_PLAN_ENDPOINTS = {"billing_page", "billing_checkout", "billing_success", "billing_portal", "logout", "account_password"}
ADMIN_ONLY = {"check_page", "check_report", "admin_test_account", "free_check_leads"}


def open_locally() -> bool:
    """On your own computer with no login set up, everything is open, like before accounts existed."""
    return not config.PRODUCTION and not config.APP_PASSWORD and not accounts.admin_emails()


def website(raw: str) -> str:
    """What people type ("joes.com", "www.joes.com ", "Joes.com/") into a real address. Stray punctuation
    and a mistyped https:// are fixed the same way as on the free check. Before, an owner who typed
    "joesac.com," or "https//joesac.com" on the setup page waited for a job that could not open the site."""
    url = free_check.tidy_url(raw).strip("/")
    # A scheme typed right ("HTTPS://Joes.com") stays as typed.
    if (m := re.match(r"https?://", (raw or "").strip(), re.IGNORECASE)) and url.lower().startswith(m[0].lower()):
        url = m[0] + url[len(m[0]):]
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


def public_url(path: str) -> str:
    """Absolute link for emails and Stripe. Never built from the request's Host header in production,
    so nobody can make us email a sign-in link that points at their own site."""
    base = config.PUBLIC_URL or (request.host_url.rstrip("/") if not config.PRODUCTION else "")
    if not base:
        raise RuntimeError("Set PUBLIC_URL (for example https://app.ravenmarkx.com).")
    return base + path


def my_clients() -> list[str]:
    if g.admin:
        return brands.list_clients()
    existing = set(brands.list_clients())
    return [c for c in accounts.owned_slugs(g.user["id"]) if c in existing] if g.user else []


def _can_see_client(slug: str) -> bool:
    return g.admin or (g.user is not None and accounts.owner_of(slug) == g.user["id"])


def _rate_ok(bucket: dict, key: str, limit: int, seconds: int = 900) -> bool:
    recent = [t for t in bucket.get(key, []) if time.time() - t < seconds]
    bucket[key] = recent
    return len(recent) < limit


_scheduler_pid = None


@app.before_request
def _ensure_scheduler():
    """Start the background timers once, inside the process that serves requests."""
    global _scheduler_pid
    if config.PRODUCTION and _scheduler_pid != os.getpid():
        with _scheduler_lock:
            if _scheduler_pid != os.getpid():
                _scheduler_pid = os.getpid()
                start_scheduler()


@app.before_request
def _gatekeeper():
    g.user, g.admin = None, False
    if open_locally():
        g.admin = True
        return None
    if session.get("uid"):
        g.user = accounts.get_user(session["uid"])
        if not g.user:
            session.clear()
    g.admin = bool(session.get("ok")) or accounts.is_admin(g.user)  # "ok" = signed in with APP_PASSWORD
    if request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if not g.user and not g.admin:
        return redirect(url_for("login", next=request.full_path if request.method == "GET" else None))
    if g.admin:
        return None
    if request.endpoint in ADMIN_ONLY:
        abort(404)
    if request.endpoint not in NO_PLAN_ENDPOINTS and not accounts.has_access(g.user):
        flash("Pick a plan below to open the rest of Ravenmark.", "bad")
        return redirect(url_for("billing_page"))
    # Ownership: every route that names a business, draft or job checks it here, in one place.
    args = request.view_args or {}
    if "slug" in args and not _can_see_client(args["slug"]):
        abort(404)
    if "draft_id" in args:
        d = store.get(args["draft_id"])
        if not d or not _can_see_client(d["client"]):
            abort(404)
    if "job_id" in args:
        j = _jobs.get(args["job_id"])
        if not j or j.get("owner") != g.user["id"]:
            abort(404)
    if request.args.get("client") and not _can_see_client(request.args["client"]):
        abort(404)
    return None


def _sign_in(user: dict):
    fc = session.get("free_check")  # a fresh session on sign-in, but keep what they typed in the free check
    session.clear()
    if fc:
        session["free_check"] = fc
    session.permanent = True
    session["uid"] = user["id"]


def _next_url(default: str) -> str:
    nxt = request.values.get("next") or ""
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else default


def _send_link(email: str, purpose: str, next_path: str = "") -> tuple[str, str]:
    """Email a one-time link. purpose is confirm, reset or exists. Returns (dev_link, error)."""
    ip = request.remote_addr or "?"
    if not _rate_ok(_link_ips, ip, 10) or accounts.recent_link_count(email) >= 3:
        return "", "Too many emails. Wait 15 minutes and try again."
    _link_ips.setdefault(ip, []).append(time.time())
    token = accounts.make_link_token(email)
    link = public_url(url_for("login_verify", token=token, next=next_path or None))
    words = {
        "confirm": ("Confirm your email", "Confirm your email to finish setting up your Ravenmark account.", "CONFIRM EMAIL"),
        "reset": ("Reset your password", "Tap the button to choose a new password.", "RESET PASSWORD"),
        "exists": ("You already have an account", "Someone tried to sign up with this email, but you already have a Ravenmark account. "
                   "Tap the button to sign in and choose a new password.", "SIGN IN"),
    }[purpose]
    subject, line, button = words
    body = f"{line} The link works once, for {accounts.LINK_MINUTES} minutes.\n\n{link}\n\nIf you didn't ask for this, ignore this email."
    html = (
        '<div style="background:#0b0b0d;padding:40px 16px;font-family:Helvetica,Arial,sans-serif">'
        '<div style="max-width:440px;margin:0 auto;background:#16141a;border:1px solid #2a2730;border-radius:12px;padding:32px;color:#f2ede4">'
        '<div style="font-weight:700;letter-spacing:.18em;font-size:13px;margin-bottom:24px">RAVENMARK</div>'
        f'<div style="font-size:22px;font-weight:700;margin-bottom:10px">{subject}</div>'
        f'<div style="color:#a8a29a;font-size:15px;line-height:1.5;margin-bottom:26px">{line} It works once, for {accounts.LINK_MINUTES} minutes.</div>'
        f'<a href="{link}" style="display:inline-block;background:#f2ede4;color:#0b0b0d;text-decoration:none;font-weight:700;'
        f'font-size:14px;letter-spacing:.08em;padding:14px 22px;border-radius:6px">{button}</a>'
        '<div style="color:#6f6a63;font-size:13px;line-height:1.5;margin-top:28px">If you did not ask for this, ignore this email. '
        'Nothing changes without this button.</div></div></div>')
    try:
        if not mailer.send_system(email, f"Ravenmark: {subject.lower()}", body, html=html):
            if config.PRODUCTION:
                raise RuntimeError("Email isn't set up on the server.")
            return link, ""  # local testing without email: show the link on the page instead
        return "", ""
    except Exception as e:
        traceback.print_exc()
        return "", (f"We couldn't send the email. {e}" if not config.PRODUCTION else "We couldn't send the email. Try again in a minute.")


def _auth_page(mode: str, **kw):
    kw.setdefault("error", "")
    return render_template("login.html", mode=mode, password_login=bool(config.APP_PASSWORD), next=_next_url(""),
                           min_pw=accounts.MIN_PASSWORD, bare=True, **kw)


@app.route("/login", methods=["GET", "POST"])
def login():
    if open_locally():
        return redirect(url_for("home"))
    if request.method == "GET":
        return _auth_page("login", email="")
    ip = request.remote_addr or "?"
    email = accounts.normalize_email(request.form.get("email", ""))
    if request.form.get("admin_password") is not None:  # shared admin password, tucked away on the page
        recent = [t for t in _failed.get(ip, []) if time.time() - t < 300]
        everyone = sum(1 for ts in _failed.values() for t in ts if time.time() - t < 300)
        if not config.APP_PASSWORD:
            return _auth_page("login", email="", error="Admin password sign-in is turned off.")
        if len(recent) >= 5 or everyone >= 30:
            return _auth_page("login", email="", error="Too many tries. Wait 5 minutes and try again.")
        if hmac.compare_digest(request.form.get("admin_password", "").encode(), config.APP_PASSWORD.encode()):
            _failed.pop(ip, None)
            session.clear()
            session.permanent = True
            session["ok"] = True
            return redirect(_next_url(url_for("home")))
        _failed[ip] = recent + [time.time()]
        return _auth_page("login", email="", error="Wrong admin password.")

    mine = [t for t in _pw_failed.get(email, []) if time.time() - t < 900]
    if not mailer.EMAIL_RE.match(email) or not request.form.get("password"):
        return _auth_page("login", email=email, error="Enter your email and password.")
    if not _rate_ok(_pw_ips, ip, 20) or len(mine) >= 8:
        return _auth_page("login", email=email, error="Too many tries. Wait 15 minutes, or reset your password.")
    user = accounts.check_password(email, request.form["password"])
    if not user:
        _pw_failed[email] = mine + [time.time()]
        _pw_ips.setdefault(ip, []).append(time.time())
        return _auth_page("login", email=email, error="Wrong email or password.")
    _pw_failed.pop(email, None)
    if not user["email_verified"]:
        dev_link, err = _send_link(email, "confirm")
        return _auth_page("sent", email=email, dev_link=dev_link, error=err,
                          sent_why="Confirm your email first. We sent you a new link.")
    _sign_in(user)
    accounts.touch_login(user["id"])
    if not accounts.has_access(user) and not accounts.is_admin(user):
        return redirect(url_for("billing_page"))
    return redirect(_next_url(url_for("home")))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if open_locally():
        return redirect(url_for("home"))
    if request.method == "GET":
        fc = free_check.get(session["free_check"]) if session.get("free_check") else None
        return _auth_page("signup", email=(fc or {}).get("email") or "")
    email = accounts.normalize_email(request.form.get("email", ""))
    pw = request.form.get("password", "")
    if not mailer.EMAIL_RE.match(email):
        return _auth_page("signup", email=email, error="Enter a valid email address.")
    if problem := accounts.password_problem(pw):
        return _auth_page("signup", email=email, error=problem)
    made = accounts.create_unverified(email, pw)
    # Same page either way, so nobody can use sign-up to find out who has an account.
    dev_link, err = _send_link(email, "confirm" if made else "exists", "" if made else "/billing?reset=1")
    return _auth_page("sent", email=email, dev_link=dev_link, error=err,
                      sent_why="We sent you a link to confirm your email. Open it to finish setting up your account.")


@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "GET":
        return _auth_page("forgot", email="")
    email = accounts.normalize_email(request.form.get("email", ""))
    if not mailer.EMAIL_RE.match(email):
        return _auth_page("forgot", email=email, error="Enter a valid email address.")
    dev_link, err = ("", "")
    if accounts.get_by_email(email):
        dev_link, err = _send_link(email, "reset", "/billing?reset=1")
    return _auth_page("sent", email=email, dev_link=dev_link, error=err,
                      sent_why="If that email has an account, we sent a link to reset the password.")


@app.route("/login/verify", methods=["GET", "POST"])
def login_verify():
    token = request.values.get("token", "")
    if request.method != "POST":  # only the button press spends the link. Email scanners send GET and HEAD.
        return render_template("login_confirm.html", email=accounts.peek_token(token), token=token,
                               next=_next_url(""), bare=True)
    email = accounts.use_token(token)
    if not email:
        flash("That link expired or was already used. Sign in, or reset your password to get a new one.", "bad")
        return redirect(url_for("login"))
    user = accounts.get_or_create(email)
    _sign_in(user)
    session["link_at"] = time.time()  # lets them set a new password without the old one, for a few minutes
    if not user.get("password_hash"):
        flash("Choose a password so you can sign in with it from now on.")
        return redirect(url_for("billing_page") + "#password")
    if not accounts.has_access(user) and not accounts.is_admin(user):
        return redirect(url_for("billing_page"))
    return redirect(_next_url(url_for("home")))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Billing ----------

@app.get("/billing")
def billing_page():
    u = g.user
    return render_template("billing.html", u=u, plans=billing.PLANS, min_pw=accounts.MIN_PASSWORD,
                           reset_ok=time.time() - session.get("link_at", 0) < RESET_WINDOW, ready=billing.configured(),
                           test_mode=billing.test_mode(), trial_days=billing.TRIAL_DAYS,
                           active=accounts.has_access(u) if u else g.admin, admin=g.admin)


RESET_WINDOW = 15 * 60


@app.post("/account/password")
def account_password():
    u = g.user
    if not u:
        abort(404)
    new = request.form.get("new_password", "")
    fresh_link = time.time() - session.get("link_at", 0) < RESET_WINDOW
    if u.get("password_hash") and not fresh_link and not accounts.check_password(u["email"], request.form.get("current_password", "")):
        flash("Your current password is wrong. Forgot it? Sign out, sign in with an email link, then set a new one here.", "bad")
    elif problem := accounts.password_problem(new):
        flash(problem, "bad")
    else:
        accounts.set_password(u["id"], new)
        session.pop("link_at", None)
        flash("Password saved. Next time, sign in with your email and password.")
    return redirect(url_for("billing_page") + "#password")


DEMO_SLUG = "demo-hvac"


@app.route("/admin/test-account", methods=["GET", "POST"])
def admin_test_account():
    """Admins make a customer account with free access, to see the app the way customers do."""
    if request.method == "POST":
        email = accounts.normalize_email(request.form.get("email", ""))
        pw = request.form.get("password", "")
        if not mailer.EMAIL_RE.match(email):
            flash("Enter a valid email address.", "bad")
        elif accounts.is_admin({"email": email}):
            flash("That's an admin email, so it would see everything. Use a different one, like yourname+test@outlook.com.", "bad")
        elif (old := accounts.get_by_email(email)):
            if old.get("subscription_id") and old.get("subscription_status") in ("active", "trialing", "past_due"):
                flash("That account already pays through Stripe. Cancel its plan first if you want it free.", "bad")
            else:
                accounts.update_user(old["id"], email_verified=1, subscription_status="comped", had_trial=1)
                if request.form.get("demo") and DEMO_SLUG in brands.list_clients() and not accounts.owned_slugs(old["id"]):
                    owner = accounts.owner_of(DEMO_SLUG)
                    if owner is None or accounts.get_user(owner) is None or accounts.get_user(owner)["subscription_status"] == "comped":
                        accounts.set_owner(DEMO_SLUG, old["id"])
                flash(f"{email} already had an account, so it now has free access. Its password didn't change.")
        elif problem := accounts.password_problem(pw):
            flash(problem, "bad")
        elif not (u := accounts.create_unverified(email, pw)):
            flash("That email already has an account.", "bad")
        else:
            accounts.update_user(u["id"], email_verified=1, subscription_status="comped", had_trial=1)
            if request.form.get("demo") and DEMO_SLUG in brands.list_clients():
                owner = accounts.owner_of(DEMO_SLUG)
                if owner is None or accounts.get_user(owner) is None or accounts.get_user(owner)["subscription_status"] == "comped":
                    accounts.set_owner(DEMO_SLUG, u["id"])
            flash(f"Made {email}. Sign out, then sign in with that email and password to see the customer view.")
        return redirect(url_for("admin_test_account"))
    return render_template("admin_test_account.html", users=accounts.comped_users(), min_pw=accounts.MIN_PASSWORD,
                           owned={u["id"]: accounts.owned_slugs(u["id"]) for u in accounts.comped_users()},
                           demo_ok=DEMO_SLUG in brands.list_clients())


@app.post("/billing/checkout")
def billing_checkout():
    if not g.user:
        flash("Sign in with your email to subscribe.", "bad")
        return redirect(url_for("billing_page"))
    if accounts.has_access(g.user) and g.user["subscription_id"]:
        return redirect(url_for("billing_page"))
    if not billing.configured():
        flash("Billing isn't set up yet.", "bad")
        return redirect(url_for("billing_page"))
    args = (request.form.get("plan", ""), public_url(url_for("billing_success")) + "?session_id={CHECKOUT_SESSION_ID}",
            public_url(url_for("billing_page")))
    try:
        try:
            url = billing.checkout_url(g.user, *args)
        except Exception as e:
            if not (g.user["stripe_customer_id"] and billing.is_missing(e)):
                raise
            billing.forget_stripe(g.user)  # a leftover test-mode customer: start fresh
            url = billing.checkout_url(accounts.get_user(g.user["id"]), *args)
    except Exception as e:
        traceback.print_exc()
        flash(f"Couldn't open checkout. {e}", "bad")
        return redirect(url_for("billing_page"))
    return redirect(url, code=303)


@app.get("/billing/success")
def billing_success():
    if g.user and request.args.get("session_id"):
        try:
            g.user = billing.finish_checkout(request.args["session_id"], g.user) or g.user
        except Exception:
            traceback.print_exc()  # the webhook will catch up
    if g.user and accounts.has_access(g.user):
        flash("You're in. Add your business to get started." if not my_clients() else "Your plan is active.")
        return redirect(url_for("onboard_page") if not my_clients() else url_for("home"))
    flash("Payment is still processing. This page updates once Stripe confirms it.")
    return redirect(url_for("billing_page"))


@app.post("/billing/portal")
def billing_portal():
    try:
        return redirect(billing.portal_url(g.user, public_url(url_for("billing_page"))), code=303)
    except Exception as e:
        if billing.is_missing(e):
            billing.forget_stripe(g.user)
            flash("That was an old test plan, so we cleared it. Pick a plan below.", "ok")
            return redirect(url_for("billing_page"))
        flash(f"Couldn't open billing. {e}", "bad")
        return redirect(url_for("billing_page"))


@app.post("/stripe/webhook")
def stripe_webhook():
    try:
        billing.handle_webhook(request.get_data(), request.headers.get("Stripe-Signature", ""))
    except ValueError as e:
        return {"error": str(e)}, 400
    return {"ok": True}


# ---------- Plan limits (admins have none) ----------
RUN_EVERY = timedelta(days=7)
CHECK_EVERY = timedelta(days=1)


def _next_allowed(last_iso: str | None, every: timedelta) -> datetime | None:
    """When the next run is allowed, or None if it's allowed now."""
    if g.admin or not last_iso:
        return None
    nxt = datetime.fromisoformat(last_iso[:19]) + every
    return nxt if nxt > datetime.now() else None


@app.get("/healthz")
def healthz():
    return {"ok": True}


# /static/share.png is the free check's link preview image. Link preview bots (X, Facebook,
# LinkedIn) obey robots.txt, so it must be allowed or shared links show no picture.
ROBOTS_TXT = (
    "User-agent: *\nAllow: /free-check\nAllow: /signup\nAllow: /static/share.png\nDisallow: /\n"
)


@app.get("/robots.txt")
def robots_txt():
    """Crawlers may read the free check and sign-up pages. Everything else is private customer space."""
    return ROBOTS_TXT, 200, {"Content-Type": "text/plain; charset=utf-8"}


# ---------- Growth agent (Ravenmark marketing itself, see growth.py) ----------

@app.post("/api/growth/drafts")
def growth_add_drafts():
    if not growth.token_ok(request.headers.get("Authorization", "")):
        abort(404)
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):  # a bare list of drafts crashed with a server error on data.get
        return {"error": "send {\"run_id\": \"...\", \"drafts\": [...]}"}, 400
    try:
        return growth.add(data.get("drafts"), str(data.get("run_id", ""))[:60])
    except ValueError as e:
        return {"error": str(e)}, 400


@app.get("/api/growth/status")
def growth_status():
    if not growth.token_ok(request.headers.get("Authorization", "")):
        abort(404)
    return growth.status()

AGENT_LABELS = {"visibility": "Visibility", "content": "Content", "ads": "Ads"}

# Background jobs (onboarding, agent runs). They run one at a time so cost tracking stays per job.
# A job that arrives while another is running waits in line ("queued") instead of being refused.
_jobs: dict[str, dict] = {}
# What an owner sees while their business is set up. Matches onboard.onboard, which writes no posts and asks no AI apps.
ONBOARD_STEPS = ["Reading your website", "Keeping only the facts we can quote from your site",
                 "Looking up businesses you compete with", "Writing your plan and the questions customers ask AI apps"]
_job_lock = threading.Lock()
ACTIVE = ("queued", "running")


def _start_job(title: str, fn, done_url: str, steps: list[str] | None = None, note: str = "") -> str:
    owner = None if g.admin else g.user["id"]
    if owner is not None and any(j["status"] in ACTIVE and j.get("owner") == owner for j in _jobs.values()):
        abort(409, "You already have a job in progress. It will be ready soon.")
    job_id = uuid.uuid4().hex[:8]
    job = {"id": job_id, "title": title, "status": "queued", "log": [], "done_url": done_url, "error": "",
           "owner": owner, "steps": steps or [], "note": note}
    _jobs[job_id] = job

    def target():
        with _job_lock:
            job["status"] = "running"
            try:
                result = fn(job["log"].append)
                if callable(done_url):
                    job["done_url"] = done_url(result)
                job["status"] = "done"
            except Exception as e:
                job["status"] = "failed"
                job["error"] = str(e)
                job["log"].append(traceback.format_exc(limit=2))

    threading.Thread(target=target, daemon=True).start()
    return job_id


@app.context_processor
def _globals():
    if request.endpoint in PUBLIC_ENDPOINTS or not (g.get("admin") or g.get("user")):
        return {"all_clients": [], "agents": AGENT_LABELS, "current_client": None, "pending_total": 0,
                "scheduled_total": 0, "mock": config.mock_mode(), "login_enabled": False, "is_admin": False, "me": None, "solo": False, "biz": None, "paid": False}
    mine = set(my_clients())
    return {"all_clients": sorted(mine), "agents": AGENT_LABELS,
            "current_client": request.view_args.get("slug") if request.view_args else request.args.get("client"),
            "pending_total": (sum(1 for d in store.list_drafts(status="pending") if d["client"] in mine) if g.admin
                              else (week_todo_count(sorted(mine)[0]) if mine else 0)), "mock": config.mock_mode(),
            "scheduled_total": sum(1 for d in store.list_scheduled() if d["client"] in mine),
            "login_enabled": not open_locally(), "is_admin": g.admin, "me": g.user, "solo": not g.admin,
            "biz": (brands.load(sorted(mine)[0]) if (not g.admin and mine) else None),
            "can_add_client": g.admin or not mine,
            "paid": g.admin or accounts.has_access(g.user)}


# ---------- Scheduler: sends due emails while the dashboard is running ----------

def _is_due(d: dict, now: datetime | None = None) -> bool:
    return bool(d.get("scheduled_for")) and d["scheduled_for"] <= (now or datetime.now()).isoformat(timespec="minutes")


OWNER_SEND_ERROR = "Our email service had a problem with this one. Try scheduling it again in a few minutes."


def send_due_now() -> int:
    """Send every email whose time has come. Social posts aren't sent, they just show as due."""
    sent = 0
    for d in store.list_scheduled():
        if d["status"] != "scheduled" or not mailer.is_email(d) or not _is_due(d):
            continue
        if not store.claim_for_send(d["id"]):
            continue
        try:
            log = mailer.send_draft(d, brands.load(d["client"]))
            store.finish_send(d["id"], log)
            sent += 1
        except Exception as e:  # back to approved with the reason, never retried on its own
            log = {"error": str(e), "at": datetime.now().isoformat(timespec="seconds")}
            if not isinstance(e, ValueError):
                # ValueErrors are our own plain rules ("Add a mailing address ..."). Anything else is a mail
                # server error like "Resend said 403: {...}" that owners saw raw on the Calendar page.
                log["owner_error"] = OWNER_SEND_ERROR
            store.unschedule(d["id"], "approved", log)
    return sent


def start_scheduler(every_seconds: int = 30):
    # A send that was cut off mid-way (app closed) is not retried, since some emails may have gone out.
    for d in store.list_scheduled():
        if d["status"] == "sending":
            store.unschedule(d["id"], "approved", {"error": "Sending was interrupted when the app closed. Check the outbox "
                                                   "or your sent mail before scheduling it again."})

    def loop():
        while True:
            try:
                send_due_now()
            except Exception:
                traceback.print_exc()
            time.sleep(every_seconds)

    threading.Thread(target=loop, daemon=True, name="scheduler").start()

    def track_loop():  # weekly GEO checks; slow, so kept off the email thread
        while True:
            try:
                run_due_autopilot()
            except Exception:
                traceback.print_exc()
            try:
                run_due_tracking()
            except Exception:
                traceback.print_exc()
            time.sleep(300)

    threading.Thread(target=track_loop, daemon=True, name="tracker").start()


def run_due_tracking() -> int:
    ran = 0
    for slug in brands.list_clients():
        owner = accounts.owner_of(slug)
        if owner is not None and not accounts.has_access(accounts.get_user(owner)):
            continue  # customer's plan ended, so stop spending on their business
        b = brands.load(slug)
        if not tracking.is_due(b):
            continue
        with _job_lock:  # one paid job at a time, so per-job costs stay accurate
            if not tracking.is_due(b):
                continue
            try:
                tracking.run_check(b, "weekly")
                ran += 1
            except Exception:
                traceback.print_exc()  # the error is saved on the client and shown in the app
    return ran


# ---------- Weekly autopilot: write each customer's batch on Monday morning and tell them ----------

AUTOPILOT_WEEKDAY, AUTOPILOT_HOUR = 0, 7   # Monday 7am, server time (TZ=America/Chicago on Render)
BEHIND = 6  # this many things still waiting means they're behind, so remind instead of piling on more


def customer_agents() -> list[str]:
    return [a for a in AGENTS if a not in HIDDEN_FROM_CUSTOMERS]


def _autopilot_state(b) -> dict:
    p = b.folder / "autopilot.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _autopilot_save(b, **changes):
    (b.folder / "autopilot.json").write_text(json.dumps({**_autopilot_state(b), **changes}, indent=2), encoding="utf-8")


def _weekly_note(email: str, subject: str, line: str, button: str) -> None:
    link = public_url("/week")
    body = f"{line}\n\n{link}\n\nNothing goes out until you say so."
    html = (
        '<div style="background:#f7f6f3;padding:40px 16px;font-family:Helvetica,Arial,sans-serif">'
        '<div style="max-width:460px;margin:0 auto;background:#fff;border:1px solid #e8e6e1;border-radius:14px;padding:32px;color:#16171a">'
        '<div style="font-weight:700;letter-spacing:.18em;font-size:12px;color:#ff4801;margin-bottom:22px">RAVENMARK</div>'
        f'<div style="font-size:22px;font-weight:700;margin-bottom:10px">{escape(subject)}</div>'
        f'<div style="color:#55524c;font-size:15px;line-height:1.55;margin-bottom:24px">{escape(line)}</div>'
        f'<a href="{link}" style="display:inline-block;background:#16171a;color:#fff;text-decoration:none;font-weight:700;'
        f'font-size:15px;padding:14px 22px;border-radius:10px">{escape(button)}</a>'
        '<div style="color:#8a867f;font-size:13px;line-height:1.5;margin-top:26px">Nothing goes out until you say so. '
        'We send this note once a week.</div></div></div>')
    mailer.send_system(email, subject, body, html=html)


def _ready_subject(groups: list[str]) -> str:
    """Subject of the Monday "you're behind" note. It said "You have 6 posts ready" even when the 6 were emails and
    website fixes, so now it names them, or says "things" for a mix."""
    n = len(groups)
    names = {"email": ("email", "emails"), "social": ("post", "posts"), "website": ("website fix", "website fixes")}
    one, many = names[groups[0]] if groups and len(set(groups)) == 1 else ("thing", "things")
    return f"You have {n} {one if n == 1 else many} ready for your OK"


def run_due_autopilot(now: datetime | None = None) -> int:
    """Monday morning: write this week's posts for every paying customer who has made a batch before, then email them.
    If they still have a pile waiting, skip the writing (it costs money) and just remind them."""
    now = now or datetime.now()
    slot = tracking.last_slot(AUTOPILOT_WEEKDAY, AUTOPILOT_HOUR, now)
    done = 0
    for slug in brands.list_clients():
        owner_id = accounts.owner_of(slug)
        owner = accounts.get_user(owner_id) if owner_id is not None else None
        if not owner or accounts.is_admin(owner) or not accounts.has_access(owner):
            continue
        b = brands.load(slug)
        st = _autopilot_state(b)
        if st.get("last_attempt", "") >= slot.isoformat():
            continue  # already handled this week (or tried and failed: never loop on spend)
        runs = store.list_runs(slug, limit=1)
        if not runs or runs[0]["created_at"][:19] >= slot.isoformat():
            _autopilot_save(b, last_attempt=now.isoformat(timespec="seconds"))
            continue  # never made a first batch, or already made one this week
        _autopilot_save(b, last_attempt=now.isoformat(timespec="seconds"))
        todo = [d["group"] for d in week_items(slug) if d["status"] in ("pending", "approved")]
        waiting = len(todo)
        try:
            if waiting >= BEHIND:
                _weekly_note(owner["email"], _ready_subject(todo),
                             f"Your posts and emails for {b.name} are still waiting for you. It only takes a few minutes. "
                             "Open This week and click the button on each one.", "Open this week")
                _autopilot_save(b, last_result="reminded")
            else:
                with _job_lock:
                    result = run_agents([slug], customer_agents(), log=lambda *_: None) or {}
                # Count only what this run added. Before, the note said "We wrote 3 new things" when every
                # writer had failed and the 3 were last week's leftovers, and "We wrote 0 new things" with none.
                n = week_todo_count(slug) - waiting
                if n <= 0:
                    why = "; ".join(result.get("failures") or []) or "no new drafts"
                    _autopilot_save(b, last_result=f"failed: {why[:200]}")
                    continue
                _weekly_note(owner["email"], "Your marketing for this week is ready",
                             f"We wrote {n} new {'thing' if n == 1 else 'things'} for {b.name}: social posts, an email for your "
                             "customers and quick website fixes. Look them over and click the button on each one.", "Open this week")
                _autopilot_save(b, last_result="wrote")
            done += 1
        except Exception as e:
            traceback.print_exc()
            _autopilot_save(b, last_result=f"failed: {str(e)[:200]}")
    return done


def _next_autopilot(now: datetime | None = None) -> datetime:
    """When the weekly autopilot next writes a batch, the next Monday 7am. Before, the owner's home screen said
    "Every Monday morning we write your new posts" but showed a week after their last batch as the next one,
    so a first batch made on a Thursday read "Your next batch: Thursday" while it was really written Monday."""
    return tracking.last_slot(AUTOPILOT_WEEKDAY, AUTOPILOT_HOUR, now or datetime.now()) + timedelta(days=7)


def _default_when() -> str:
    t = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    return t.isoformat(timespec="minutes")


def _schedule_info(d: dict, brand_cache: dict) -> dict:
    if d["client"] not in brand_cache:
        brand_cache[d["client"]] = brands.load(d["client"])
    b = brand_cache[d["client"]]
    email = mailer.is_email(d)
    return {"email": email, "blockers": mailer.blockers(d, b), "contacts": len(mailer.recipients(d, b)) if email else 0,
            "default_when": _default_when(), "due": _is_due(d) and d["status"] == "scheduled"}


@app.get("/")
def home():
    """Start page: what needs attention, every client at a glance, recent runs."""
    mine = my_clients()
    if not g.admin:  # a customer has exactly one business, so Home is that business
        return client(mine[0]) if mine else redirect(url_for("onboard_page"))
    drafts = [d for d in store.list_drafts() if d["client"] in mine]
    pending = [d for d in drafts if d["status"] == "pending"]
    all_runs = [r for r in store.list_runs(limit=200) if set(r["clients"].split(",")) & set(mine)]
    clients, todo = [], []
    for slug in mine:
        b = brands.load(slug)
        hist = store.geo_history(slug)
        # Not "mine": reusing that name left it holding the last client's drafts after the loop, so
        # the due check below compared client names against drafts and "Post N things now" never showed.
        waiting = [d for d in pending if d["client"] == slug]
        flagged = sum(1 for d in waiting if d["meta"].get("claims"))
        runs = [r for r in all_runs if slug in r["clients"].split(",")]
        asks = b.get("needs_confirmation") or []
        moved = geo.changes(hist)
        track = tracking.settings(b)
        if moved and (moved["delta"] < 0 or moved["lost"]):
            lost = "; no longer named for " + ", ".join(f"\"{x['query']}\"" for x in moved["lost"][:2]) if moved["lost"] else ""
            todo.insert(0, ("visibility", "bad", f"{b.name}'s GEO score went {moved['from']} to {moved['to']}",
                            f"Since {moved['since'][:10]}{lost}", url_for("client", slug=slug) + "#geo", "See why"))
        if track["last_error"]:
            todo.insert(0, ("alert", "bad", f"Weekly GEO check failed for {b.name}", _track_error(track)[:120],
                            url_for("client", slug=slug) + "#geo", "Open"))
        c = {"slug": slug, "name": b.name, "city": b.get("city"), "industry": b.get("industry"),
             "delta": moved["delta"] if moved else None, "tracking": track["enabled"],
             "website": b.get("website"), "score": hist[-1]["score"] if hist else None,
             "pending": len(waiting), "flagged": flagged, "asks": len(asks), "has_voice": bool(b.voice()),
             "last_run": runs[0]["created_at"] if runs else None}
        clients.append(c)
        if flagged:
            todo.append(("alert", "bad", f"Fix {flagged} flagged draft{'s' if flagged != 1 else ''}",
                         f"{b.name} has claims the fact checker couldn't back up", url_for("index", client=slug, flagged=1), "Fix"))
        if len(waiting) > flagged:
            n = len(waiting) - flagged
            todo.append(("inbox", "plain", f"Review {n} draft{'s' if n != 1 else ''}", f"{b.name}, ready to approve or reject",
                         url_for("index", client=slug), "Review"))
        if asks:
            todo.append(("help", "warn", f"Ask {b.name} {len(asks)} question{'s' if len(asks) != 1 else ''}",
                         "Facts we couldn't prove from their site", url_for("client", slug=slug), "View"))
        if c["score"] is None:
            todo.append(("visibility", "visibility", f"Measure {b.name}'s GEO score", "Run the Visibility agent",
                         url_for("client", slug=slug), "Open"))
        if not c["has_voice"]:
            todo.append(("mic", "content", f"Teach {b.name}'s voice", "Paste a few real posts so drafts sound like the owner",
                         url_for("voice_page", slug=slug), "Teach"))
    failed = [d for d in drafts if d["status"] == "approved" and d["send_log"].get("error")]
    due = [d for d in store.list_scheduled() if d["client"] in mine and d["status"] == "scheduled" and not mailer.is_email(d) and _is_due(d)]
    ready = [d for d in drafts if d["status"] == "approved" and not d["send_log"].get("error")]
    if failed:
        todo.insert(0, ("alert", "bad", f"{len(failed)} scheduled email{'s' if len(failed) != 1 else ''} didn't go out",
                        failed[0]["send_log"]["error"][:120], url_for("scheduled_page"), "See why"))
    if due:
        todo.insert(0, ("clock", "content", f"Post {len(due)} thing{'s' if len(due) != 1 else ''} now",
                        "Scheduled social posts are due. Post them, then mark them posted", url_for("scheduled_page"), "Open"))
    if ready:
        todo.append(("clock", "plain", f"Schedule {len(ready)} approved draft{'s' if len(ready) != 1 else ''}",
                     "Approved but no send time yet", url_for("index", status="approved"), "Schedule"))
    if not clients:
        todo.append(("plus", "plain", "Onboard your first client", "Paste their website to start", url_for("onboard_page"), "Start"))
    by_agent = Counter(d["agent"] for d in pending)
    steps = [("Onboard a client", bool(clients)), ("Run agents", bool(all_runs)),
             ("Review drafts", bool(drafts) and not pending), ("Export approved", any(d["status"] in ("approved", "posted") for d in drafts))]
    return render_template(
        "home.html", clients=clients, todo=todo, by_agent=by_agent, runs=all_runs[:6], steps=steps,
        spend=sum(r["cost_usd"] for r in all_runs), pending_n=len(pending),
        flagged_n=sum(c["flagged"] for c in clients), approved_n=sum(1 for d in drafts if d["status"] == "approved"),
    )


# ---------- Customer "This week": one card per thing, one obvious button each ----------

SOCIAL_APPS = {"instagram": ("Instagram", "https://www.instagram.com/"),
               "linkedin": ("LinkedIn", "https://www.linkedin.com/feed/"),
               "facebook": ("Facebook", "https://www.facebook.com/")}
WEBSITE_KINDS = ("seo_fix",)
HIDDEN_FROM_CUSTOMERS = ("ads",)  # running ads is its own skill; added back later as a done-for-you upgrade


def _week_group(d: dict) -> str | None:
    if d["agent"] in HIDDEN_FROM_CUSTOMERS or d["kind"] in mailer.ONE_TO_ONE + ("email_sequence",):
        return None  # follow-up sequences need to go to new leads one by one, not to the whole list
    if mailer.is_email(d):
        return "email"
    if d["kind"] in WEBSITE_KINDS:
        return "website"
    if d["agent"] == "content":
        return "social"
    return None  # reports (SEO audit, AI report) live on Home


def _other_cards(groups: list[str]) -> str:
    """"1 other email", "2 other posts", "3 other things on this page" for a mix. Filling a blank fills it in emails and
    website fixes too, and the message used to call every one of them a post."""
    n = len(groups)
    names = {"email": ("email", "emails"), "social": ("post", "posts"), "website": ("website fix", "website fixes")}
    one, many = names[groups[0]] if len(set(groups)) == 1 else ("thing on this page", "things on this page")
    return f"{n} other {one if n == 1 else many}"


def week_items(slug: str) -> list[dict]:
    out, b = [], brands.load(slug)
    for d in store.list_drafts(client=slug):
        grp = _week_group(d)
        if not grp or d["status"] == "rejected":
            continue
        if d["status"] in ("pending", "approved") and (new := blanks.fill(d, b, grp == "email")):
            store.update(d["id"], title=new[0], body=new[1])  # answers we already know, plus first names and unsubscribe lines
            d["title"], d["body"] = new
        d["group"] = grp
        d["app"] = next((v for k, v in SOCIAL_APPS.items() if d["kind"].startswith(k)), None)
        d["blank_qs"] = blanks.find(d["title"] + "\n" + d["body"])
        d["blanks"] = bool(d["blank_qs"])
        d["imgs"] = images.names(d) if grp == "social" else []
        out.append(d)
    return out


def week_todo_count(slug: str) -> int:
    return sum(1 for d in week_items(slug) if d["status"] in ("pending", "approved"))


@app.template_filter("plain_when")
def _plain_when(iso, with_time: bool = True) -> str:
    """A saved time like "2026-12-20T09:00" in plain words, "Sun, Dec 20 at 9:00 AM". Before, the
    owner's week screen showed "Goes out 2026-12-20 at 09:00" and "Emailed 2026-12-18". The year is
    added only when it isn't this year. Anything unreadable is shown as it was saved."""
    try:
        t = datetime.fromisoformat(str(iso or "").strip()[:19])
    except ValueError:
        return str(iso or "")
    day = f"{t:%a}, {t:%b} {t.day}" + (f", {t.year}" if t.year != datetime.now().year else "")
    if not with_time:
        return day
    return f"{day} at {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


@app.template_filter("track_error")
def _track_error(track: dict) -> str:
    """A failed weekly check as "Thu, Dec 31 at 2:41 PM: <error>", with the year when it isn't this
    year. Older saves have the time baked into the message ("Dec 31 02:41 PM: ...") and show as saved."""
    err, at = track.get("last_error") or "", track.get("last_error_at") or ""
    return f"{_plain_when(at)}: {err}" if err and at else err


@app.template_filter("short_day")
def _short_day(iso) -> str:
    """A saved time like "2026-12-18T10:15" as a short "Dec 18", for the narrow date column on the
    Calendar page's sent list. Before, owners saw "12-18". Anything unreadable is shown as saved."""
    try:
        t = datetime.fromisoformat(str(iso or "").strip()[:19])
    except ValueError:
        return str(iso or "")
    return f"{t:%b} {t.day}"


@app.template_filter("other_year")
def _other_year(iso) -> str:
    """The year of a saved time, like "2026", only when it isn't this year, else "". The Calendar page's
    sent list shows it under the short "Dec 18". Before, from Jan 1 last year's sends read as this
    year's, since the narrow column had no year and only a hover showed it."""
    try:
        t = datetime.fromisoformat(str(iso or "").strip()[:19])
    except ValueError:
        return ""
    return str(t.year) if t.year != datetime.now().year else ""


@app.template_filter("stamp")
def _stamp(iso) -> str:
    """A saved time like "2026-12-31T14:22:05" as a compact "12-31 14:22" for the admin Home "Recent
    runs" and Site check "Recent checks" lists, with the year in front ("2026-12-31 14:22") when it
    isn't this year. Before, both cut the year off, so from Jan 1 last year's runs read as this
    year's. Anything unreadable is shown as saved."""
    raw = str(iso or "").strip()
    try:
        t = datetime.fromisoformat(raw[:19])
    except ValueError:
        return raw
    return f"{t:%m-%d %H:%M}" if t.year == datetime.now().year else f"{t:%Y-%m-%d %H:%M}"


# Plain names for the score breakdown on the owner's home screen. The labels are saved with each
# snapshot (geo.score), so they are translated here and the admin view keeps the technical names.
OWNER_LABELS = {
    "Business schema on homepage": "Your business details marked up for Google and AI apps (schema)",
    "AI crawlers allowed": "AI apps are allowed to read your site",
    "Sitemap": "A list of your pages for search engines (sitemap)",
    "llms.txt": "A short guide to your site for AI apps (llms.txt)",
    "HTTPS": "A secure site address (https)",
    "robots.txt": "A file that tells search engines what to read (robots.txt)",
    "Title and meta description": "A page title and search summary",
    "Clear H1 heading": "A clear main heading on your homepage",
    "Enough text for AI to quote (500+ words)": "Enough words on your homepage for AI to quote (500 or more)",
    "FAQ content": "Common questions answered on your site",
    "Image alt text": "Pictures described in words (alt text)",
    "Internal links (10+)": "Links between your own pages (10 or more)",
}


@app.template_filter("owner_label")
def _owner_label(label) -> str:
    """A score breakdown label in plain words for owners. Before, they read "Business schema on
    homepage" and "Clear H1 heading". Labels without a plain version are shown as saved."""
    text = str(label or "")
    if text.endswith(" of 1 tracked AI questions"):  # saved before geo.score said "of 1 tracked AI question"
        return text[:-1]
    return OWNER_LABELS.get(text, text)


_TITLE_META = re.compile(r"^title (\d+) chars, meta (\d+) chars$")
_ALT_MISSING = re.compile(r"^(\d+) of (\d+) missing$")


@app.template_filter("owner_measured")
def _owner_measured(measured) -> str:
    """What we found for a score line, in plain words for owners. Before, the breakdown on the owner's
    home screen read "title 45 chars, meta 0 chars" and "3 of 12 missing". Anything else is shown as saved.
    With nothing missing it read "All 4 described", and "All 1 described" for a homepage with one picture."""
    text = str(measured or "")
    if m := _TITLE_META.match(text):
        t, d = int(m.group(1)), int(m.group(2))
        # One character is "1 character". Before, a one-letter title or a placeholder summary (".")
        # read "Title is 1 characters".
        chars = lambda n: f"{n} character{'' if n == 1 else 's'}"  # noqa: E731
        return ", ".join([f"title is {chars(t)}" if t else "no page title",
                          f"search summary is {chars(d)}" if d else "no search summary"]).capitalize()
    if m := _ALT_MISSING.match(text):
        n, total = int(m.group(1)), int(m.group(2))
        if not total:
            return "No pictures on your homepage"
        if not n:  # a homepage with one picture (often just the logo) read "All 1 described"
            return "Your 1 picture is described" if total == 1 else f"All {total} pictures described"
        return f"{n} of {total} picture{'s' if total != 1 else ''} not described"
    if text.startswith("blocked: "):
        return "Blocked for " + text[len("blocked: "):]
    if text in ("1 words", "1 links"):  # saved before geo.score said "1 word" / "1 link"
        return text[:-1]
    return text


@app.template_filter("blanks_marked")
def _blanks_marked(text: str):
    """Escape the text and highlight every [CONFIRM: ...] blank, so owners see what's missing."""
    from markupsafe import Markup, escape
    out = blanks.BLANK_RE.sub(lambda m: f'<mark class="blank" title="Fill this in below">{(m.group(1).strip() or "missing detail")}?</mark>', str(escape(text or "")))
    return Markup(out.replace("{first_name}", '<span class="merge" title="Each person sees their own first name">First name</span>'))


@app.get("/week")
def week():
    mine = my_clients()
    if g.admin or not mine:
        return redirect(url_for("index"))
    slug = mine[0]
    b = brands.load(slug)
    items = week_items(slug)
    todo = [d for d in items if d["status"] in ("pending", "approved")]
    order = {"email": 0, "social": 1, "website": 2}
    todo.sort(key=lambda d: (order[d["group"]], d["id"]))
    for d in todo:
        if d["group"] == "email":
            d["sched"] = _schedule_info(d, {d["client"]: b})
            others = [p for p in d["sched"]["blockers"] if not p.startswith("Fill in the blanks")]
            d["setup_needed"] = [p for p in others if "Email your customers on Home" in p]
            d["other_blockers"] = [p for p in others if p not in d["setup_needed"]]
            need = [w for w, hit in (("your customer list", any("email list" in p for p in d["setup_needed"])),
                                     ("your mailing address", any("mailing address" in p for p in d["setup_needed"])),
                                     ("where replies should go", any("replies" in p for p in d["setup_needed"]))) if hit]
            d["setup_text"] = ", ".join(need[:-1]) + (" and " if len(need) > 1 else "") + need[-1] if need else ""
    sending = [d for d in items if d["status"] in ("scheduled", "sending")]
    done = sorted((d for d in items if d["status"] == "posted"), key=lambda d: d.get("sent_at") or "", reverse=True)[:12]
    return render_template("week.html", b=b, todo=todo, sending=sending, done=done, default_when=_default_when(),
                           contact_count=len(mailer.contacts(b)))


@app.post("/week/<int:draft_id>")
def week_action(draft_id: int):
    d = store.get(draft_id) or abort(404)
    action = request.form.get("action", "")
    back = redirect(url_for("week") + f"#d{draft_id}")
    b = brands.load(d["client"])
    if action == "save" and mailer.is_email(d) and d["status"] in ("sending", "posted"):
        # Save changes on a page loaded before the email went out. Before, it rewrote the sent email and said
        # "Saved your changes.", so the owner thought the fix went out and Done showed words nobody got.
        flash("Too late to change this one. It already went out to your list." if d["status"] == "posted"
              else "Too late to change this one. It's going out to your list right now.", "bad")
    elif action == "save":
        store.update(draft_id, body=_form_text("body", d["body"]), title=_form_text("title", d["title"]))
        if d["status"] in ("scheduled", "approved"):
            store.unschedule(draft_id, "pending")
            flash("Saved. It's back in your list, so send it again when it looks right.")
        else:
            flash("Saved your changes.")
    elif action == "posted":
        store.mark_posted(draft_id)
        flash("Nice. Moved to Done.")
    elif action == "skip" and mailer.is_email(d) and d["status"] in ("sending", "posted"):
        # Skip on a page loaded before the email went out. Before, it marked a sent email as skipped,
        # told the owner "It won't come back" and dropped it from Done, though everyone already got it.
        flash("Too late to skip this one. It already went out to your list." if d["status"] == "posted"
              else "Too late to skip this one. It's going out to your list right now.", "bad")
    elif action == "skip":
        store.unschedule(draft_id, "rejected") if d["status"] == "scheduled" else store.update(draft_id, status="rejected")
        flash("Skipped. It won't come back.")
    elif action == "undo":
        # "Don't send" was clicked on a page loaded before the email went out. Before, it moved an email
        # that was sending or already sent back to the list, where it could go to everyone a second time.
        if mailer.is_email(d) and d["status"] in ("sending", "posted"):
            flash("Too late to stop this one. It already went out to your list." if d["status"] == "posted"
                  else "Too late to stop this one. It's going out to your list right now.", "bad")
        else:
            store.unschedule(draft_id, "pending")
            flash("Moved back to your list.")
    elif action == "test":
        try:
            log = mailer.send_test(d, b, request.form.get("test_to", ""))
            if log["failed"]:
                # Resend failures come back in the log instead of raising. Before, the owner was told
                # "Test sent ... Check your inbox." for a test that never left.
                app.logger.warning("week test email failed for draft %s: %s", draft_id, log["failed"][0])
                flash("The test didn't send. Check the address and try again in a few minutes.", "bad")
            else:
                flash("Sending isn't switched on yet, so the test was saved, not sent." if log["mode"] == "dry run"
                      else f"Test sent to {request.form.get('test_to')}. Check your inbox.")
        except ValueError as e:
            flash(f"The test didn't send. {e}", "bad")  # our own plain words, like "Enter a valid email address"
        except Exception as e:
            # Mail server errors like "(535, b'5.7.8 Username and Password not accepted')" mean nothing to owners.
            app.logger.warning("week test email failed for draft %s: %s", draft_id, e)
            flash("The test didn't send. Check the address and try again in a few minutes.", "bad")
    elif action == "fill":
        qs = blanks.find(d["title"] + "\n" + d["body"])
        pairs = {q: request.form.get(f"blank{i}", "") for i, q in enumerate(qs)}
        if not any(v.strip() for v in pairs.values()):
            flash("Type an answer in at least one box first.", "bad")
            return back
        b = blanks.remember(b, pairs)
        also = []  # groups of the other cards that lost a blank, so the message names them right
        for other in store.list_drafts(client=d["client"]):
            if other["status"] in ("pending", "approved") and (grp := _week_group(other)) and \
                    (new := blanks.fill(other, b, mailer.is_email(other), pairs if other["id"] == draft_id else None)):
                store.update(other["id"], title=new[0], body=new[1])
                if other["id"] != draft_id and \
                        len(blanks.find(new[0] + "\n" + new[1])) < len(blanks.find(other["title"] + "\n" + other["body"])):
                    also.append(grp)
        now = store.get(draft_id)
        left = len(blanks.find(now["title"] + "\n" + now["body"]))
        flash(("Filled in." if not left else f"Saved. {left} blank{'s' if left != 1 else ''} left.") +
              (f" We also filled the same blank in {_other_cards(also)}." if also else "") +
              " We'll remember your answers for next time.")
    elif action == "send" and d["status"] in ("sending", "posted", "rejected"):
        # A second click or an old tab. schedule() leaves these alone, but the owner was told "Sending now".
        flash({"sending": "This one is already going out to your list.", "posted": "This one already went out.",
               "rejected": "You skipped this one, so it wasn't sent."}[d["status"]], "bad")
    elif action == "send":
        when = request.form.get("when", "") if request.form.get("later") else datetime.now().isoformat(timespec="minutes")
        problems = mailer.blockers(d, b)
        if d["meta"].get("claims") and not request.form.get("claims_ok"):
            problems.append("Tick the box to say you checked the lines we couldn't confirm.")
        try:
            when_dt = datetime.fromisoformat(when)
        except ValueError:
            problems.append("Pick a day and time.")
        else:
            # A day already gone was saved as is, so the email went out at once while the owner was told
            # "Done. It goes to your list Friday, December 18 ...". Ask for a later time instead.
            if request.form.get("later") and when_dt < datetime.now().replace(second=0, microsecond=0):
                problems.append("That time has already passed. Pick a later day, or click Send it now.")
        if problems:
            flash("Not sent yet. " + " ".join(problems), "bad")
        else:
            if d["status"] == "pending":
                store.update(draft_id, status="approved")
            store.schedule(draft_id, when[:16])
            # _plain_when adds the year when it isn't this year. Before, "Friday, January 02 at 09:00 AM"
            # had no year, so a day picked in the wrong year read as if it were set right.
            flash("Sending now. It goes out to your list within a minute." if not request.form.get("later") else
                  f"Done. It goes to your list {_plain_when(when)}.")
    else:
        abort(400)
    return back


@app.get("/drafts")
def index():
    if not g.admin and request.endpoint == "index" and my_clients():
        return redirect(url_for("week"))
    f = {k: request.args.get(k) or None for k in ("client", "agent", "status")}
    if "status" not in request.args:
        f["status"] = "pending"
    mine = set(my_clients())
    everything = [d for d in store.list_drafts(client=f["client"]) if d["client"] in mine]
    drafts, cache = [d for d in store.list_drafts(**f) if d["client"] in mine], {}
    for d in drafts:
        if d["status"] in ("approved", "scheduled"):
            d["sched"] = _schedule_info(d, cache)
    return render_template(
        "drafts.html",
        drafts=drafts, smtp=mailer.smtp_settings(),
        statuses=store.STATUSES,
        counts=Counter(d["status"] for d in everything),
        agent_counts=Counter(d["agent"] for d in everything if d["status"] == "pending"),
        f=f,
    )


def _form_text(name: str, default: str) -> str:
    """A text box as the owner sees it. Browsers send a textarea's line breaks as \r\n, but drafts
    are saved with \n, so every multi-line draft read as edited. Pressing Schedule, Send me a test or
    Mark posted on an approved draft sent it back to pending with "Edited after approval"."""
    v = request.form.get(name)
    return default if v is None else v.replace("\r\n", "\n").replace("\r", "\n")


@app.post("/draft/<int:draft_id>")
def update_draft(draft_id: int):
    action = request.form["action"]
    d = store.get(draft_id) or abort(404)
    back = redirect(url_for("index", **request.args.to_dict()) + f"#d{draft_id}")
    body, title = _form_text("body", d["body"]), _form_text("title", d["title"])
    edited = body != d["body"] or title != d["title"]
    if (action == "save" or edited) and mailer.is_email(d) and d["status"] in ("sending", "posted"):
        # Save on a page loaded before the send. Before, it rewrote the sent email, so the drafts page
        # showed words nobody got. The owner's This week page refuses this too.
        flash("This email already went out, so its words can't change now." if d["status"] == "posted"
              else "This email is going out right now, so its words can't change.", "bad")
        return back
    if action == "save" or edited:
        store.update(draft_id, body=body, title=title)
        if edited and d["status"] in ("approved", "scheduled"):
            store.unschedule(draft_id, "pending")  # approval covered the old wording, so review it again
            flash("Edited after approval, so it went back to pending. Approve it again when it looks right.")
            return back
        if action == "save":
            return back
        d = store.get(draft_id)
    b = brands.load(d["client"])
    if action == "schedule":
        when = request.form.get("when", "")
        problems = mailer.blockers(d, b)
        if d["meta"].get("claims") and not request.form.get("claims_ok"):
            problems.append("Tick the box confirming you fixed or checked the flagged claims.")
        try:
            when_dt = datetime.fromisoformat(when)
        except ValueError:
            problems.append("Pick a date and time.")
        else:
            # A time already gone was saved as is, so the draft went out at once while the page said
            # "Scheduled for Fri Dec 18 ...". The owner's week page refuses this too.
            if when_dt.replace(tzinfo=None) < datetime.now().replace(second=0, microsecond=0):
                problems.append("That time has already passed. Pick a later time.")
        if d["status"] not in ("approved", "scheduled"):
            problems.append("Approve it before scheduling.")
        if problems:
            flash("Not scheduled. " + " ".join(problems), "bad")
        else:
            store.schedule(draft_id, when[:16])
            # The day in plain words, with the year when it isn't this year. Before, the year was left
            # out, so a day typed into the wrong year ("2028" for "2027") read as if it were set right.
            flash(f"Scheduled for {_plain_when(when)}." +
                  ("" if mailer.is_email(d) else " Auto-posting isn't connected for this channel yet, so it will show as due for you to post."))
    elif action == "unschedule" and mailer.is_email(d) and d["status"] in ("sending", "posted"):
        # Cancel schedule on a page loaded before the send. Before, it moved the sent email back to
        # approved and wiped its send log, so scheduling it again sent it to the whole list twice.
        flash("This email already went out, so it stays marked as sent." if d["status"] == "posted"
              else "This email is going out right now, so it can't be taken off the schedule.", "bad")
    elif action == "unschedule":
        store.unschedule(draft_id, "approved")
        flash("Removed from the schedule. It's still approved.")
    elif action == "test":
        try:
            log = mailer.send_test(d, b, request.form.get("test_to", ""))
            if log.get("failed"):
                # Resend failures come back in the log instead of raising, so this used to say "Test sent".
                flash(f"Test failed: {log['failed'][0]}", "bad")
            else:
                flash(f"Test saved to {log['where']} (dry run, nothing sent)." if log["mode"] == "dry run"
                      else f"Test sent to {request.form.get('test_to')}.")
        except Exception as e:
            flash(f"Test failed: {e}", "bad")
    elif action == "posted":
        store.mark_posted(draft_id)
    elif action == "approved" and d["meta"].get("auto_schedule") and d["status"] == "pending":
        if growth.schedule_outreach(d):
            flash(f"Approved. Sending to {d['meta'].get('to')} in about a minute.")
        else:
            flash("Not sent. " + " ".join(mailer.blockers(d, b)), "bad")
    elif action in ("approved", "rejected", "pending") and mailer.is_email(d) and d["status"] in ("sending", "posted"):
        # A page loaded before the send, or Back to pending on a sent email. Before, it moved the email
        # back, where approving it again could send it to the whole list twice, and rejecting a sent
        # outreach email made the growth agent forget that person was already emailed.
        flash("This email already went out, so it stays marked as sent." if d["status"] == "posted"
              else "This email is going out right now, so it can't be moved.", "bad")
    elif action in ("approved", "rejected", "pending"):
        if d["status"] == "scheduled":
            store.unschedule(draft_id, action)
        else:
            store.update(draft_id, status=action)
    return back


def _images_locked(d: dict) -> str:
    """Why an email's pictures can't change now, or "" if they can. Before, Attach or Remove on a page
    loaded before the send changed a sent email's pictures, so the page showed images nobody got, and a
    removal during the send dropped the picture from the emails still going out."""
    if not mailer.is_email(d) or d["status"] not in ("sending", "posted"):
        return ""
    return ("This email already went out, so its images can't change now." if d["status"] == "posted"
            else "This email is going out right now, so its images can't change.")


def _images_changed(d: dict) -> str:
    """Approval covered the old pictures too, so a change sends it back for review."""
    if d["status"] in ("approved", "scheduled"):
        store.unschedule(d["id"], "pending")
        return " It went back to pending, so approve it again when it looks right." if g.admin else ""
    return ""


@app.post("/draft/<int:draft_id>/images")
def upload_images(draft_id: int):
    d = store.get(draft_id) or abort(404)
    back = redirect((url_for("week") if not g.admin else url_for("index", **request.args.to_dict())) + f"#d{draft_id}")
    if locked := _images_locked(d):
        flash(locked, "bad")
        return back
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if not files:
        flash("Pick an image first.", "bad")
        return back
    added, refused = 0, []
    for f in files:
        try:
            images.add(d, f.read(images.MAX_BYTES + 1))
            added += 1
        except ValueError as e:
            refused.append(f"{f.filename[:60]}: {e}")
    msg = f"Added {added} image{'s' if added != 1 else ''}." if added else "No images added."
    if added:
        msg += _images_changed(d)
    if refused:
        msg += " Skipped " + "; ".join(refused[:3])
    flash(msg, "bad" if refused else "")
    return back


@app.post("/draft/<int:draft_id>/images/<name>/delete")
def delete_image(draft_id: int, name: str):
    d = store.get(draft_id) or abort(404)
    if locked := _images_locked(d):
        flash(locked, "bad")
    elif images.remove(d, name):
        flash("Image removed." + _images_changed(d))
    return redirect((url_for("week") if not g.admin else url_for("index", **request.args.to_dict())) + f"#d{draft_id}")


@app.get("/draft/<int:draft_id>/images/<name>")
def draft_image(draft_id: int, name: str):
    d = store.get(draft_id) or abort(404)
    p = images.path(draft_id, name) if name in images.names(d) else None
    if not p:
        abort(404)
    resp = send_file(p, mimetype=images.MIME[name.rsplit(".", 1)[1]], as_attachment=bool(request.args.get("download")),
                     download_name=f"draft-{draft_id}-{images.names(d).index(name) + 1}.{name.rsplit('.', 1)[1]}")
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Content-Security-Policy"] = "default-src 'none'"
    return resp


@app.errorhandler(404)
def not_found(_e):
    """A wrong or cut-off link (often a free check report link) gets a Ravenmark page with a way back,
    not Flask's bare "Not Found". API paths keep a plain 404 so callers see no page."""
    if request.path.startswith("/api/"):
        return Response("Not Found", status=404, mimetype="text/plain")
    return render_template("not_found.html", bare=True), 404


@app.errorhandler(413)
def too_big(_e):
    flash("That upload was over 25 MB. Send fewer or smaller images at a time.", "bad")
    ref = request.referrer or ""
    return redirect(ref if ref.startswith(request.host_url) else url_for("index"))


@app.get("/export.csv")
def export():
    f = {k: request.args.get(k) or None for k in ("client", "agent", "status")}
    mine = set(my_clients())
    rows = [d for d in store.list_drafts(client=f["client"], agent=f["agent"], status=f["status"] or "approved") if d["client"] in mine]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "client", "agent", "kind", "title", "body", "when", "status"])
    for d in rows:
        w.writerow([d["id"], d["client"], d["agent"], d["kind"], d["title"], d["body"],
                    d["meta"].get("suggested_day") or d["meta"].get("send_timing", ""), d["status"]])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=approved_drafts.csv"})


def _brand_or_404(slug: str):
    """The business for a /client/<slug> page, or a "page not found" when there is none. Before, a
    link to a business that no longer exists (or a typo in it) crashed the voice, doc, email,
    tracking and check now pages with a server error, while the business home page already said not found."""
    try:
        return brands.load(slug)
    except FileNotFoundError:
        abort(404)


@app.get("/client/<slug>")
def client(slug: str):
    b = _brand_or_404(slug)
    if not g.admin and not tracking.settings(b).get("customer_default_set"):
        tracking.save(b, enabled=True, customer_default_set=True)  # customers get weekly checks without a switch
    history = store.geo_history(slug)
    if history:  # older snapshots may list the client itself among the "others"
        for a in history[-1]["detail"].get("answers", []):
            a["businesses"] = [x for x in a.get("businesses") or [] if not geo._mentioned(b, x, [])]
    job_running = next((j["id"] for j in _jobs.values() if j["status"] in ACTIVE
                        and j.get("owner") == (g.user or {}).get("id") and not g.admin), None)
    return render_template(
        "client.html" if g.admin else "my_home.html",
        b=b, job_running=job_running,
        geo=history[-1]["detail"] if history else None,
        history=history[-12:],
        docs=b.docs(),
        voice=b.voice(),
        runs=store.list_runs(slug),
        next_run=_next_allowed(store.list_runs(slug, limit=1)[0]["created_at"] if store.list_runs(slug, limit=1) else None, RUN_EVERY),
        next_batch=_next_autopilot(),
        pending=len(store.list_drafts(client=slug, status="pending")) if g.admin else week_todo_count(slug),
        sender=mailer.sender(b), smtp=mailer.smtp_settings(),
        track=tracking.settings(b), track_cost=tracking.estimate(b), days=tracking.DAYS,
        track_next=tracking.next_slot(tracking.settings(b)), track_due=tracking.is_due(b),
        changed=geo.changes(history),
        contacts_text="\n".join(f"{c['email']}, {c['first_name']}".rstrip(", ") for c in mailer.contacts(b, include_unsubscribed=True)),
        unsub_text="\n".join(sorted(mailer.unsubscribed(b))),
        contact_count=len(mailer.contacts(b)),
        unsub_count=len(mailer.unsubscribed(b)),
    )


@app.get("/client/<slug>/doc/<name>")
def doc(slug: str, name: str):
    docs = _brand_or_404(slug).docs()
    if name not in docs:
        abort(404)
    return render_template("doc.html", slug=slug, name=name, text=docs[name])


@app.post("/client/<slug>/run")
def run_client(slug: str):
    runs = store.list_runs(slug, limit=1)
    wait = _next_allowed(runs[0]["created_at"] if runs else None, RUN_EVERY)
    if wait:
        # Plain date, like "Mon, Dec 7". Before, owners read "Monday, December 07".
        flash(f"You can make a new batch once a week. The next one opens {_plain_when(wait.isoformat(), with_time=False)}.", "bad")
        return redirect(url_for("client", slug=slug))
    chosen = [a for a in request.form.getlist("agents") if a in AGENTS] or list(AGENTS)
    if not g.admin:  # customers don't see ads yet, so don't pay to write them
        chosen = [a for a in chosen if a not in HIDDEN_FROM_CUSTOMERS] or ["content"]
    job_id = _start_job(f"Run {', '.join(AGENT_LABELS[a] for a in chosen)} for {slug}" if g.admin else "Writing your marketing",
                        lambda log: run_agents([slug], chosen, log=log),
                        url_for("index", client=slug) if g.admin else url_for("week"))
    return redirect(url_for("job", job_id=job_id))


@app.route("/client/<slug>/voice", methods=["GET", "POST"])
def voice_page(slug: str):
    b = _brand_or_404(slug)
    error, pasted = "", None
    if request.method == "POST":
        pasted = request.form.get("samples", "")
        try:
            llm.reset_usage()
            voice.learn(b, pasted)
            return redirect(url_for("client", slug=slug) + "#voice")
        except ValueError as e:
            error = str(e)
        except llm.AgentError as e:
            # Owners used to see server settings like "Check AZURE_OPENAI_API_KEY". Admin keeps the detail.
            app.logger.warning("voice learn failed for %s: %s", slug, e)
            error = str(e) if g.admin else VOICE_TRY_LATER
    # On an error, keep what they just pasted. Before, a too-short paste was wiped and the box
    # went back to the old saved samples, so the owner lost their writing.
    existing = (b.folder / "voice_samples.txt")
    samples = pasted if pasted is not None else (existing.read_text(encoding="utf-8") if existing.exists() else "")
    return render_template("voice.html", b=b, error=error, samples=samples)


VOICE_TRY_LATER = "We couldn't read your writing just now. Your text is still below. Please try again in a few minutes."


@app.route("/onboard", methods=["GET", "POST"])
def onboard_page():
    if not g.admin and my_clients():
        flash("Your plan covers one business. It's already set up.", "bad")
        return redirect(url_for("client", slug=my_clients()[0]))
    if request.method == "GET":
        fc = free_check.get(session["free_check"]) if session.get("free_check") and not g.admin else None
        return render_template("onboard.html", fc=fc or {})
    url = website(request.form["url"])
    slug = onboarding.slugify(request.form.get("slug", "")) if (g.admin and request.form.get("slug")) else ""
    city = request.form.get("city", "").strip()
    owner = None if g.admin else g.user["id"]

    def work(log):
        llm.reset_usage()
        made = onboarding.onboard(url, slug=slug, city=city, log=log, unique=owner is not None)
        if owner is not None:
            accounts.set_owner(made, owner)
        log(f"Estimated cost: ${llm.usage_summary()['cost_usd']:.2f}")
        return made

    # The job thread has no request context, so build the result link without url_for.
    job_id = _start_job(f"Onboard {url}" if g.admin else "Setting up your business", work, lambda made: f"/client/{made}",
                        steps=ONBOARD_STEPS, note="You can leave this page and come back. Your home screen will be ready when it's done.")
    return redirect(url_for("job", job_id=job_id))


@app.route("/check", methods=["GET", "POST"])
def check_page():
    if request.method == "GET":
        return render_template("check.html", recent=site_check.recent())
    url = website(request.form["url"])
    name = request.form.get("name", "")
    questions = request.form.get("questions", "").splitlines()
    job_id = _start_job(f"Check {url}", lambda log: site_check.run(url, name, questions, log=log),
                        lambda check_id: f"/check/{check_id}")
    return redirect(url_for("job", job_id=job_id))


@app.get("/check/<check_id>")
def check_report(check_id: str):
    r = site_check.load(check_id) if check_id.replace("-", "").isalnum() else None
    return render_template("check_report.html", r=r) if r else abort(404)


# ---------- Free public check: "Does AI recommend you?" (the lead magnet) ----------

@app.template_global()
def public_base() -> str:
    """The app's public address (no trailing slash) for canonical links and share previews."""
    return config.PUBLIC_URL or request.host_url.rstrip("/")


def _free_page(**kw):
    kw.setdefault("error", "")
    kw.setdefault("values", {})
    # Stable public address for the share preview (og:url) and canonical link
    base = public_base()
    kw.setdefault("page_url", base + "/free-check")
    # Picture for link previews (LinkedIn, iMessage, Slack). Served from /static, which is public.
    kw.setdefault("share_image", base + url_for("static", filename="share.png"))
    return render_template("free_check.html", bare=True, **kw)


def _site_name(url: str) -> str:
    """The website as a visitor would say it ("joesac.com"). Read from the parsed address, so a
    link pasted with ?ref=fb, #contact or a :port after the name still shows just the name."""
    host = urlparse(url if "://" in url else "https://" + url).hostname or url
    return host.removeprefix("www.")


@app.route("/free-check", methods=["GET", "POST"])
def free_check_page():
    if request.method == "GET":
        return _free_page(step="start")
    if request.form.get("company_site"):  # hidden box only bots fill in
        abort(400)
    values, error = free_check.clean_inputs(request.form)
    if error:
        return _free_page(step="start", values=values, error=error), 400
    ip = request.remote_addr or "?"
    if not _rate_ok(_free_ips, ip, 6, 3600):
        return _free_page(step="start", values=values,
                          error="You've run a lot of checks in a short time. Please try again in an hour."), 429
    # The shared daily limit for everyone. Before, a first-time visitor who hit it was told they had
    # "run a lot of checks in a short time" and to come back in an hour, which was wrong on both counts.
    if free_check.audits_today() >= free_check.caps()["audits"]:
        return _free_page(step="start", values=values,
                          error="Our free checks are full for today. Please try again tomorrow."), 429
    _free_ips.setdefault(ip, []).append(time.time())
    audit = site_audit.audit(values["url"])
    if "error" in audit:
        return _free_page(step="start", values=values,
                          error="We couldn't open that website. Check the address and try again."), 400
    values["url"] = audit.get("url") or values["url"]
    return redirect(url_for("free_check_view", check_id=free_check.create(values, ip, audit)))


@app.get("/free-check/<check_id>")
def free_check_view(check_id: str):
    r = free_check.get(check_id) or abort(404)
    common = {"r": r, "domain": _site_name(r["url"]),
              "questions": free_check.questions(r["city"], r["business_type"])}
    if r["status"] == "new":
        return _free_page(step="email", fix_count=free_check.fix_count(r), **common)
    if r["status"] == "running":
        return _free_page(step="running", **common)
    fixes = free_check.fixes(r)
    # The email step said "We found 6 things", then the report listed only "3 quick fixes" with no word
    # on the rest. The total goes to the report so it can say these are the biggest of all it found.
    return _free_page(step="report", fixes=fixes, first_step=free_check.first_step(fixes),
                      fix_total=free_check.fix_count(r), s=free_check.summary(r), **common)


@app.post("/free-check/<check_id>")
def free_check_email(check_id: str):
    r = free_check.get(check_id) or abort(404)
    email = accounts.normalize_email(request.form.get("email", ""))
    if not mailer.EMAIL_RE.match(email):
        # Browsers accept "joe@gmail" in an email box, but we refuse it. The box came back empty, so the
        # visitor had to type it again with no hint. Keep what they typed and show the shape we need.
        return _free_page(step="email", r=r, fix_count=free_check.fix_count(r),
                          domain=_site_name(r["url"]), email=request.form.get("email", "").strip()[:200],
                          questions=free_check.questions(r["city"], r["business_type"]),
                          error="That email doesn't look complete. Check it and try again, like you@business.com."), 400
    if free_check.claim_ai(check_id, email) == "start":
        free_check.spawn(check_id)
    session["free_check"] = check_id  # so sign-up and setup can fill in what they already typed
    return redirect(url_for("free_check_view", check_id=check_id))


@app.get("/admin/leads.csv")
def free_check_leads():
    buf = io.StringIO()
    rows = free_check.leads()
    cols = ["email_at", "email", "business_name", "url", "city", "business_type", "status", "cost_usd", "id"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    # A cell starting with = + - @ runs as a formula in Excel, so make it plain text.
    w.writerows([{k: ("'" + v if isinstance(v, str) and v[:1] in "=+-@" else v) for k, v in row.items()} for row in rows])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=ravenmark-free-check-leads.csv"})


@app.get("/scheduled")
def scheduled_page():
    mine = set(my_clients())
    items, cache = [d for d in store.list_scheduled() if d["client"] in mine], {}
    for d in items:
        d["sched"] = _schedule_info(d, cache)
    days = {}
    for d in items:
        days.setdefault((d["scheduled_for"] or "")[:10], []).append(d)
    failed = [d for d in store.list_drafts(status="approved") if d["client"] in mine and d["send_log"].get("error")]
    return render_template("scheduled.html", days=days, failed=failed, sent=store.list_sent(15, sorted(mine)),
                           smtp=mailer.smtp_settings(), today=datetime.now().date().isoformat())


@app.post("/scheduled/<int:draft_id>")
def scheduled_action(draft_id: int):
    action = request.form.get("action")
    if action == "unschedule":
        store.unschedule(draft_id, "approved")
    elif action == "posted":
        store.mark_posted(draft_id)
    return redirect(url_for("scheduled_page"))


@app.post("/client/<slug>/email")
def email_settings(slug: str):
    b = _brand_or_404(slug)
    try:
        form = request.form.to_dict()
        if not g.admin:  # customers don't see the sender name or unsubscribe list, so keep what's there
            form.setdefault("from_name", mailer.sender(b).get("from_name") or b.name)
        mailer.save_sender(b, form)
        now_unsub = mailer.unsubscribed(b)
        unsub = request.form.get("unsubscribed") if g.admin else None
        if unsub is None:  # customers don't see the list, and a form without the box never wipes it
            unsub = chr(10).join(now_unsub)
        else:
            # The box comes back as it was when the page loaded. Anyone who opted out since then isn't in
            # it, and before, saving dropped them and they were emailed again. Keep every opt out that
            # wasn't on the page. One the admin saw and deleted still comes off.
            shown = request.form.get("unsubscribed_shown")
            seen = {e for l in shown.splitlines() for e in mailer._emails_in(l)} if shown is not None else set()
            unsub += chr(10) + chr(10).join(sorted(now_unsub - seen))
        saved, bad = mailer.save_contacts(b, request.form.get("contacts", ""), unsub or "")
        flash(f"Email settings saved. {saved} contact{'s' if saved != 1 else ''}." +
              (f" Skipped {len(bad)} line{'s' if len(bad) != 1 else ''} that weren't email addresses: {', '.join(bad[:3])}" if bad else ""),
              "bad" if bad else "")
    except ValueError as e:
        flash(str(e), "bad")
    return redirect(url_for("client", slug=slug) + "#email")


@app.route("/u/<slug>/<token>/<sig>", methods=["GET", "POST"])
def unsubscribe(slug: str, token: str, sig: str):
    """Link at the bottom of every customer newsletter. Gmail and Yahoo also POST here for one-click."""
    email = mailer.read_unsubscribe(slug, token, sig)
    try:
        b = brands.load(slug) if email else None
    except FileNotFoundError:
        b = None
    if not b:
        return render_template("unsubscribe.html", bad=True, bare=True), 404
    if request.method == "POST":
        mailer.unsubscribe(b, email)
        if request.form.get("List-Unsubscribe") == "One-Click":
            return "", 200
        return render_template("unsubscribe.html", done=True, name=b.name, email=email, bare=True)
    if email.lower() in mailer.unsubscribed(b):  # clicked the link again, so don't ask a second time
        return render_template("unsubscribe.html", done=True, already=True, name=b.name, email=email, bare=True)
    return render_template("unsubscribe.html", name=b.name, email=email, bare=True)


@app.post("/client/<slug>/tracking")
def tracking_settings(slug: str):
    b = _brand_or_404(slug)
    s = tracking.update_from_form(b, request.form)
    if s["enabled"] and not b.get("geo_queries"):
        # is_due never fires without buyer questions, so naming a next check (at "$0.00") promised
        # one that would never run.
        flash("Weekly tracking is on, but no check runs until there are buyer questions.")
    elif s["enabled"]:
        # A check that is already owed runs on the tracker's next pass (every 5 minutes), so say so,
        # the way the tracking card does. Before, it named the current hour ("Wed Dec 23 at 2 AM" at
        # 2:41 AM), which read as a time already gone, and padded the day ("Dec 03").
        if tracking.is_due(b):
            when = "any minute now"
        else:
            nxt = tracking.next_slot(s)
            when = f"{nxt:%a %b} {nxt.day} at {nxt.hour % 12 or 12} {'AM' if nxt.hour < 12 else 'PM'}"
        flash(f"Weekly tracking is on. Next check {when}, about ${tracking.estimate(b):.2f} each time.")
    else:
        flash("Weekly tracking is off. Nothing will run or cost money on its own.")
    return redirect(url_for("client", slug=slug) + "#geo")


@app.post("/client/<slug>/check-now")
def check_now(slug: str):
    b = _brand_or_404(slug)
    hist = store.geo_history(slug)
    wait = _next_allowed(hist[-1]["created_at"] if hist else None, CHECK_EVERY)
    if wait:
        # Plain time, like "Mon, Dec 7 at 9:05 AM". Before, owners read "Mon Dec 07 at 09:05 AM".
        flash(f"Your plan allows one manual check a day. Next one opens {_plain_when(wait.isoformat())}.", "bad")
        return redirect(url_for("client", slug=slug) + "#geo")
    if not b.get("geo_queries"):
        flash("This client has no buyer questions to ask yet.", "bad")
        return redirect(url_for("client", slug=slug))

    def work(log):
        n, m = len(b.get("geo_queries")), len(geo.active_platforms())
        log(f"Asking {n} buyer question{'s' if n != 1 else ''} on {m} AI{'s' if m != 1 else ''}, with live web search")
        r = tracking.run_check(b, "manual")
        log(f"GEO score {r['score']}/100. Cost ${r['cost_usd']:.2f}")
        return slug

    job_id = _start_job(f"GEO check for {b.name}", work, url_for("client", slug=slug) + "#geo")
    return redirect(url_for("job", job_id=job_id))


@app.get("/job/<job_id>")
def job(job_id: str):
    j = _jobs.get(job_id) or abort(404)
    return render_template("job.html", j=j)


if __name__ == "__main__":
    start_scheduler()
    app.run(debug=False, port=5000)
