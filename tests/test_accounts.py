"""Accounts, isolation between customers, plan limits and billing.

    python -m pytest tests -q
"""
import re
import shutil
from datetime import datetime

import pytest

from marketing_ai import accounts, billing, config, mailer, store
from marketing_ai import brand as brands
from marketing_ai import dashboard as dashboard_mod

ROOT_CLIENTS = config.ROOT / "clients"


@pytest.fixture
def env(tmp_path, monkeypatch):
    for k in ("SMTP_HOST", "SMTP_FROM", "SMTP_USER", "SMTP_PASSWORD", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET",
              "STRIPE_PRICE_MONTHLY", "STRIPE_PRICE_YEARLY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MARKETING_AI_MOCK", "1")
    monkeypatch.setenv("ADMIN_EMAILS", "boss@ravenmarkx.com")
    monkeypatch.setattr(config, "APP_PASSWORD", "")
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    monkeypatch.setattr(config, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(config, "CLIENTS_DIR", tmp_path / "clients")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "drafts.db")
    for slug in ("alpha", "beta"):
        shutil.copytree(ROOT_CLIENTS / "demo-hvac", tmp_path / "clients" / slug)
    from marketing_ai import dashboard
    dashboard.app.config["TESTING"] = True
    dashboard._jobs.clear()
    dashboard._link_ips.clear()
    dashboard._pw_ips.clear()
    dashboard._pw_failed.clear()

    def user(email, slug=None, status="active"):
        u = accounts.get_or_create(email)
        accounts.update_user(u["id"], subscription_status=status, subscription_id="sub_" + email[:3] if status else None)
        if slug:
            accounts.set_owner(slug, u["id"])
        return accounts.get_user(u["id"])

    alice, bob = user("alice@a.com", "alpha"), user("bob@b.com", "beta")
    carol = user("carol@c.com", status="")
    boss = user("boss@ravenmarkx.com", status="")
    store.add_drafts("alpha", "content", "r1", [{"kind": "linkedin_post", "title": "ALPHA SECRET", "body": "alpha body"}])
    store.add_drafts("beta", "content", "r2", [{"kind": "linkedin_post", "title": "BETA SECRET", "body": "beta body"}])
    ids = {d["client"]: d["id"] for d in store.list_drafts()}

    def client_for(u):
        c = dashboard.app.test_client()
        if u:
            with c.session_transaction() as s:
                s["uid"] = u["id"]
        return c

    return {"app": dashboard, "as": client_for, "alice": alice, "bob": bob, "carol": carol, "boss": boss, "ids": ids}


def test_signed_out_is_sent_to_login(env):
    r = env["as"](None).get("/drafts")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_customer_sees_only_their_business(env):
    c = env["as"](env["alice"])
    assert c.get("/client/alpha").status_code == 200
    assert c.get("/client/beta").status_code == 404
    assert c.get("/drafts?status=").headers["Location"].endswith("/week")  # customers get the simple page
    page = c.get("/week").get_data(as_text=True)
    assert "alpha body" in page and "beta body" not in page
    assert c.get("/drafts?client=beta").status_code == 404
    home = c.get("/").get_data(as_text=True)
    assert "/client/alpha" in home and "/client/beta" not in home


def test_customer_cannot_touch_another_customers_draft(env):
    c, beta = env["as"](env["alice"]), env["ids"]["beta"]
    r = c.post(f"/draft/{beta}", data={"action": "rejected", "title": "x", "body": "hacked"})
    assert r.status_code == 404
    d = store.get(beta)
    assert d["status"] == "pending" and d["body"] == "beta body"
    assert c.get(f"/draft/{beta}/images/{'0' * 32}.png").status_code == 404
    assert c.post(f"/draft/{beta}/images").status_code == 404
    assert c.post(f"/scheduled/{beta}", data={"action": "posted"}).status_code == 404
    assert store.get(beta)["status"] == "pending"


def test_export_and_scheduled_are_filtered(env):
    c = env["as"](env["alice"])
    for slug in ("alpha", "beta"):
        store.update(env["ids"][slug], status="approved")
    csv = c.get("/export.csv").get_data(as_text=True)
    assert "ALPHA SECRET" in csv and "BETA SECRET" not in csv
    for slug in ("alpha", "beta"):
        store.schedule(env["ids"][slug], "2030-01-01T09:00")
    page = c.get("/scheduled").get_data(as_text=True)
    assert "ALPHA SECRET" in page and "BETA SECRET" not in page


def test_customer_actions_on_other_business_are_blocked(env):
    c = env["as"](env["alice"])
    for path in ("/client/beta/run", "/client/beta/check-now", "/client/beta/email", "/client/beta/tracking"):
        assert c.post(path, data={}).status_code == 404, path
    assert c.get("/client/beta/voice").status_code == 404


def test_site_check_is_admin_only(env):
    assert env["as"](env["alice"]).get("/check").status_code == 404
    assert env["as"](env["boss"]).get("/check").status_code == 200


def test_admin_sees_everything(env):
    c = env["as"](env["boss"])
    page = c.get("/drafts?status=").get_data(as_text=True)
    assert "ALPHA SECRET" in page and "BETA SECRET" in page
    assert c.get("/client/beta").status_code == 200


def test_no_plan_goes_to_billing(env):
    c = env["as"](env["carol"])
    r = c.get("/drafts")
    assert r.status_code == 302 and r.headers["Location"].endswith("/billing")
    assert c.get("/billing").status_code == 200
    assert c.get("/onboard").status_code == 302


def test_one_business_per_plan(env):
    r = env["as"](env["alice"]).get("/onboard")
    assert r.status_code == 302 and "/client/alpha" in r.headers["Location"]


def test_agents_run_once_a_week(env):
    store.add_run("r-now", ["alpha"], ["content"], 1, [], {"cost_usd": 0})
    c = env["as"](env["alice"])
    r = c.post("/client/alpha/run", data={"agents": "content"})
    assert r.status_code == 302 and "/client/alpha" in r.headers["Location"]
    assert not env["app"]._jobs  # nothing started



def test_weekly_limit_holds_when_other_clients_ran_more_recently(env):
    # Before, list_runs read only the newest 200 runs of everyone, so 200 newer runs by other
    # clients made alpha look like it never ran and let it start a second batch this week.
    store.add_run("r-alpha", ["alpha"], ["content"], 1, [], {"cost_usd": 0})
    with store.connect() as conn:
        conn.execute("UPDATE runs SET created_at = ? WHERE run_id = 'r-alpha'",
                     (datetime.now().replace(microsecond=0).isoformat(),))
    for i in range(205):
        store.add_run(f"r-other-{i}", ["alpha2", "beta"], ["content"], 1, [], {"cost_usd": 0})
    with store.connect() as conn:
        conn.execute("UPDATE runs SET created_at = '9999-01-01T00:00:00' WHERE run_id != 'r-alpha'")
    assert [r["run_id"] for r in store.list_runs("alpha", limit=1)] == ["r-alpha"]  # "alpha2" is not alpha
    assert len(store.list_runs("beta", limit=300)) == 205
    c = env["as"](env["alice"])
    r = c.post("/client/alpha/run", data={"agents": "content"})
    assert r.status_code == 302 and "/client/alpha" in r.headers["Location"]
    assert not env["app"]._jobs  # nothing started

def test_other_peoples_jobs_are_hidden(env):
    env["app"]._jobs["abc12345"] = {"id": "abc12345", "title": "x", "status": "done", "log": [], "done_url": "/",
                                   "error": "", "owner": env["bob"]["id"]}
    assert env["as"](env["alice"]).get("/job/abc12345").status_code == 404
    assert env["as"](env["bob"]).get("/job/abc12345").status_code == 200


def _link_from(page: str) -> str:
    link = re.search(r'href="(https://[^"]+/login/verify\?token=[^"]+)"', page).group(1)
    assert link.startswith("https://app.ravenmarkx.com/")  # never built from the Host header
    return re.search(r"token=([\w-]+)", link).group(1)


def test_sign_up_needs_a_confirmed_email(env):
    c = env["as"](None)
    page = c.post("/signup", data={"email": "New@Person.com", "password": "a good password"},
                  headers={"Host": "evil.example"}).get_data(as_text=True)
    token = _link_from(page)
    r = c.post("/login", data={"email": "new@person.com", "password": "a good password"})
    assert "Confirm your email first" in r.get_data(as_text=True)  # can't sign in before confirming
    assert "new@person.com" in c.get(f"/login/verify?token={token}").get_data(as_text=True)
    bad = ("y" if token[0] == "x" else "x") + token[1:]  # always differs from the real token
    assert bad != token
    r = c.post("/login/verify", data={"token": bad})
    r = env["as"](None).post("/login", data={"email": "new@person.com", "password": "a good password"})
    assert "Confirm your email first" in r.get_data(as_text=True)


def test_confirm_then_password_sign_in(env):
    c = env["as"](None)
    page = c.post("/signup", data={"email": "pat@shop.com", "password": "a good password"}).get_data(as_text=True)
    r = c.post("/login/verify", data={"token": _link_from(page)})
    assert r.headers["Location"].endswith("/billing")  # confirmed, signed in, no plan yet
    r = env["as"](None).post("/login", data={"email": "pat@shop.com", "password": "a good password"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/billing")
    r = env["as"](None).post("/login/verify", data={"token": _link_from(page)})  # links work once
    assert "/login" in r.headers["Location"]


def test_sign_up_does_not_reveal_existing_accounts(env):
    accounts.set_password(env["alice"]["id"], "alice real password")
    page = env["as"](None).post("/signup", data={"email": "alice@a.com", "password": "attacker password"}).get_data(as_text=True)
    assert "Check your email" in page
    assert accounts.check_password("alice@a.com", "alice real password")  # unchanged


def test_password_is_required(env):
    r = env["as"](None).post("/login", data={"email": "alice@a.com"})
    assert "Enter your email and password" in r.get_data(as_text=True)


def test_forgot_password_resets_without_old_one(env):
    accounts.set_password(env["alice"]["id"], "forgotten password")
    c = env["as"](None)
    token = _link_from(c.post("/forgot", data={"email": "alice@a.com"}).get_data(as_text=True))
    c.post("/login/verify", data={"token": token})
    c.post("/account/password", data={"new_password": "brand new password"})
    assert accounts.check_password("alice@a.com", "brand new password")
    assert "If that email has an account" in env["as"](None).post("/forgot", data={"email": "nobody@x.com"}).get_data(as_text=True)


def test_reset_emails_are_rate_limited(env):
    c = env["as"](None)
    for _ in range(3):
        c.post("/forgot", data={"email": "alice@a.com"})
    assert "Too many emails" in c.post("/forgot", data={"email": "alice@a.com"}).get_data(as_text=True)


def test_webhook_rejects_unsigned_calls(env, monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_x")
    r = env["as"](None).post("/stripe/webhook", data=b'{"type":"customer.subscription.updated"}',
                             headers={"Stripe-Signature": "t=1,v1=bad"})
    assert r.status_code == 400


def test_subscription_sync(env, monkeypatch):
    monkeypatch.setenv("STRIPE_PRICE_YEARLY", "price_year")
    accounts.update_user(env["carol"]["id"], stripe_customer_id="cus_carol")
    now = int(datetime.now().timestamp())
    billing.sync_subscription({"id": "sub_1", "customer": "cus_carol", "status": "trialing", "trial_end": now + 86400,
                               "trial_start": now, "cancel_at_period_end": False,
                               "items": {"data": [{"price": {"id": "price_year"}, "current_period_end": now + 86400}]}})
    u = accounts.get_user(env["carol"]["id"])
    assert u["subscription_status"] == "trialing" and u["plan"] == "yearly" and u["had_trial"] == 1
    assert accounts.has_access(u)
    billing.sync_subscription({"id": "sub_1", "customer": "cus_carol", "status": "canceled", "items": {"data": []}})
    assert not accounts.has_access(accounts.get_user(env["carol"]["id"]))


def test_tracking_skips_cancelled_customers(env, monkeypatch):
    from marketing_ai import tracking
    ran = []
    monkeypatch.setattr(tracking, "is_due", lambda b: True)
    monkeypatch.setattr(tracking, "run_check", lambda b, src: ran.append(b.slug))
    accounts.update_user(env["bob"]["id"], subscription_status="canceled")
    env["app"].run_due_tracking()
    assert "alpha" in ran and "beta" not in ran


def test_link_scanners_cannot_spend_a_sign_in_link(env):
    token = accounts.make_link_token("scan@me.com")
    c = env["as"](None)
    c.head(f"/login/verify?token={token}")  # Outlook Safe Links and similar scanners
    c.get(f"/login/verify?token={token}")
    assert accounts.peek_token(token) == "scan@me.com"
    r = c.post("/login/verify", data={"token": token})
    assert r.status_code == 302 and accounts.peek_token(token) is None


def test_password_sign_in(env):
    c = env["as"](env["alice"])
    r = c.post("/account/password", data={"new_password": "short"})
    assert accounts.get_user(env["alice"]["id"])["password_hash"] is None  # too short
    c.post("/account/password", data={"new_password": "a long enough pw"})
    assert accounts.get_user(env["alice"]["id"])["password_hash"]
    fresh = env["as"](None)
    r = fresh.post("/login", data={"email": "ALICE@a.com", "password": "a long enough pw"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    assert fresh.get("/client/alpha").status_code == 200
    bad = env["as"](None).post("/login", data={"email": "alice@a.com", "password": "wrong password!"})
    assert "Wrong email or password" in bad.get_data(as_text=True)


def test_changing_password_needs_the_old_one(env):
    uid = env["alice"]["id"]
    accounts.set_password(uid, "original password")
    c = env["as"](env["alice"])  # an old session, not a fresh email link
    c.post("/account/password", data={"current_password": "guess guess", "new_password": "hijacked password"})
    assert accounts.check_password("alice@a.com", "original password")
    c.post("/account/password", data={"current_password": "original password", "new_password": "a new password"})
    assert accounts.check_password("alice@a.com", "a new password")


def test_wrong_passwords_lock_out(env):
    accounts.set_password(env["alice"]["id"], "the real password")
    c = env["as"](None)
    for _ in range(8):
        c.post("/login", data={"email": "alice@a.com", "password": "nope nope nope"})
    r = c.post("/login", data={"email": "alice@a.com", "password": "the real password"})
    assert "Too many tries" in r.get_data(as_text=True)


def test_admin_can_make_a_test_customer(env):
    shutil.copytree(ROOT_CLIENTS / "demo-hvac", config.CLIENTS_DIR / "demo-hvac")
    boss = env["as"](env["boss"])
    assert env["as"](env["alice"]).get("/admin/test-account").status_code == 404  # customers can't
    boss.post("/admin/test-account", data={"email": "boss+test@ravenmarkx.com", "password": "test account pw", "demo": "1"})
    t = env["as"](None)
    r = t.post("/login", data={"email": "boss+test@ravenmarkx.com", "password": "test account pw"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    home = t.get("/").get_data(as_text=True)
    assert "Your marketing" in home and "Demo Comfort" in home and "/client/alpha" not in home
    assert "Make my marketing" in home and "GEO" not in home and "agents" not in home.lower().split("</style>")[-1]
    assert "Free account" in t.get("/billing").get_data(as_text=True)
    r = boss.post("/admin/test-account", data={"email": "boss@ravenmarkx.com", "password": "test account pw"})
    assert accounts.get_by_email("boss@ravenmarkx.com")["subscription_status"] != "comped"


def test_admin_can_give_an_existing_account_free_access(env):
    shutil.copytree(ROOT_CLIENTS / "demo-hvac", config.CLIENTS_DIR / "demo-hvac")
    accounts.update_user(accounts.create_unverified("nopay@x.com", "their own password")["id"], email_verified=1)
    t = env["as"](None)
    t.post("/login", data={"email": "nopay@x.com", "password": "their own password"})
    r = t.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/billing")
    page = t.get("/billing").get_data(as_text=True)
    assert "Pick a plan" in page and "This week" not in page and "Calendar" not in page  # no tabs until they pay
    env["as"](env["boss"]).post("/admin/test-account", data={"email": "nopay@x.com", "password": "", "demo": "1"})
    u = accounts.get_by_email("nopay@x.com")
    assert u["subscription_status"] == "comped" and not accounts.is_admin(u)
    assert accounts.check_password("nopay@x.com", "their own password")  # password untouched
    home = t.get("/").get_data(as_text=True)
    assert "Demo Comfort" in home and "This week" in home and "Add your business" not in home  # tabs open once paid


def test_unsubscribe_link_works_once_and_cant_be_forged(env, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    b = brands.load("alpha")
    mailer.save_contacts(b, "pat@x.com, Pat\nlee@x.com", "")
    url = mailer.unsubscribe_url(b, "pat@x.com")
    msg = mailer.build({"kind": "newsletter", "title": "Hi", "body": "Hello {first_name}"}, b, "pat@x.com", "Pat")
    assert url in msg.get_content() and url in msg["List-Unsubscribe"] and msg["List-Unsubscribe-Post"]
    path = url.replace("https://app.ravenmarkx.com", "")
    anon = env["as"](None)
    assert "Unsubscribe?" in anon.get(path).get_data(as_text=True)
    assert anon.post(path, data={"List-Unsubscribe": "One-Click"}).status_code == 200  # Gmail's one-click
    assert [c["email"] for c in mailer.contacts(b)] == ["lee@x.com"]
    forged = path.rsplit("/", 1)[0] + "/" + "0" * 24
    assert anon.post(forged).status_code == 404


def test_unsubscribe_link_with_odd_characters_shows_bad_link_page(env, monkeypatch):
    """A link with a non-ASCII signature crashed with a 500 instead of the friendly bad-link page."""
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    b = brands.load("alpha")
    path = mailer.unsubscribe_url(b, "pat@x.com").replace("https://app.ravenmarkx.com", "")
    anon = env["as"](None)
    bad = path.rsplit("/", 1)[0] + "/%C3%A9"
    assert anon.get(bad).status_code == 404
    assert anon.post(bad).status_code == 404
    assert mailer.read_unsubscribe("alpha", path.split("/")[3], "\u00e9") is None


def test_unsubscribe_link_clicked_again_says_already_unsubscribed(env, monkeypatch):
    """Someone who already opted out and opens the link again shouldn't be asked "Unsubscribe?" a second time."""
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    b = brands.load("alpha")
    path = mailer.unsubscribe_url(b, "pat@x.com").replace("https://app.ravenmarkx.com", "")
    anon = env["as"](None)
    assert "Unsubscribe?" in anon.get(path).get_data(as_text=True)
    mailer.unsubscribe(b, "Pat@X.com")
    again = anon.get(path).get_data(as_text=True)
    assert "already unsubscribed" in again and "Unsubscribe?" not in again and "<form" not in again
    assert "pat@x.com" in again


def test_customer_saving_list_keeps_unsubscribes(env):
    b = brands.load("alpha")
    mailer.unsubscribe(b, "gone@x.com")
    env["as"](env["alice"]).post("/client/alpha/email", data={
        "contacts": "gone@x.com\nnew@x.com, New", "reply_to": "alice@a.com", "mailing_address": "1 Main St"})
    assert [c["email"] for c in mailer.contacts(b)] == ["new@x.com"]
    assert "gone@x.com" in mailer.unsubscribed(b)


def test_admin_saving_an_open_email_page_keeps_opt_outs_made_since(env):
    """The admin form sends back the Unsubscribed box as it was when the page loaded. Someone who used
    their unsubscribe link while the page sat open was dropped from the list on save, and emailed again."""
    b = brands.load("alpha")
    mailer.unsubscribe(b, "old@x.com")
    boss = env["as"](env["boss"])
    page = boss.get("/client/alpha").get_data(as_text=True)
    shown = re.search(r'name="unsubscribed_shown" value="([^"]*)"', page)
    assert shown and "old@x.com" in shown.group(1)
    mailer.unsubscribe(b, "late@x.com")  # clicked the link after the page loaded
    form = {"contacts": "late@x.com, Late\nnew@x.com", "reply_to": "boss@ravenmarkx.com", "mailing_address": "1 Main St",
            "unsubscribed": "old@x.com", "unsubscribed_shown": shown.group(1)}
    boss.post("/client/alpha/email", data=form)
    assert mailer.unsubscribed(b) == {"old@x.com", "late@x.com"}
    assert [c["email"] for c in mailer.contacts(b)] == ["new@x.com"]
    # The admin can still take an address off the list on purpose.
    boss.post("/client/alpha/email", data={**form, "unsubscribed": "", "unsubscribed_shown": "old@x.com\nlate@x.com"})
    assert mailer.unsubscribed(b) == set()
    # A form with no Unsubscribed box at all never wipes the list.
    mailer.unsubscribe(b, "keep@x.com")
    boss.post("/client/alpha/email", data={"contacts": "", "reply_to": "boss@ravenmarkx.com", "mailing_address": "1 Main St"})
    assert mailer.unsubscribed(b) == {"keep@x.com"}


def test_this_week_page_one_button_each(env):
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "ads", "r3", [{"kind": "meta_ad", "title": "AD HIDDEN", "body": "ad body"}])
    store.add_drafts("alpha", "content", "r3", [{"kind": "instagram_carousel", "title": "IG", "body": "ig body [CONFIRM: phone]"},
                                                {"kind": "newsletter", "title": "Fall news", "body": "Hello {first_name}"}])
    ids = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    page = a.get("/week").get_data(as_text=True)
    assert "ad body" not in page                                       # ads hidden from customers
    assert "Post to LinkedIn" in page and "Post to Instagram" in page
    assert "Fill in this blank first" in page and '<mark class="blank"' in page   # blanks are fillable on the card
    assert "Send it now" in page and "I posted it" in page
    # filling a blank on one card fills it everywhere and is remembered for the writers
    store.add_drafts("alpha", "content", "r4", [{"kind": "linkedin_post", "title": "LI2", "body": "Call [CONFIRM: business phone number]"}])
    li2 = [d for d in store.list_drafts(client="alpha") if d["title"] == "LI2"][0]["id"]
    a.post(f"/week/{ids['IG']}", data={"action": "fill", "blank0": "817-555-0100"})
    assert store.get(ids["IG"])["body"] == "ig body 817-555-0100" and store.get(li2)["body"] == "Call 817-555-0100"
    assert "817-555-0100" in brands.load("alpha").brief()
    # posted -> Done; skip -> gone
    a.post(f"/week/{ids['ALPHA SECRET']}", data={"action": "posted"})
    assert store.get(ids["ALPHA SECRET"])["status"] == "posted"
    a.post(f"/week/{ids['IG']}", data={"action": "skip"})
    assert store.get(ids["IG"])["status"] == "rejected"
    # email with no list can't send, and stays in the list
    r = a.post(f"/week/{ids['Fall news']}", data={"action": "send", "when": "2030-01-02T09:00"}, follow_redirects=True)
    assert "Not sent yet" in r.get_data(as_text=True) and store.get(ids["Fall news"])["status"] == "pending"
    # with a list and address it schedules in one click
    b = brands.load("alpha")
    mailer.save_contacts(b, "pat@x.com, Pat", "")
    a.post(f"/client/alpha/email", data={"contacts": "pat@x.com, Pat", "reply_to": "alice@a.com", "mailing_address": "1 Main St"})
    a.post(f"/week/{ids['Fall news']}", data={"action": "send", "later": "1", "when": "2030-01-02T09:00"})
    d = store.get(ids["Fall news"])
    assert d["status"] == "scheduled" and d["scheduled_for"] == "2030-01-02T09:00"
    # editing after it's scheduled pulls it back for another look
    a.post(f"/week/{ids['Fall news']}", data={"action": "save", "title": "Fall news", "body": "Hi {first_name}"})
    assert store.get(ids["Fall news"])["status"] == "pending"
    # Send it now queues it for the next scheduler pass
    a.post(f"/week/{ids['Fall news']}", data={"action": "send"})
    d = store.get(ids["Fall news"])
    assert d["status"] == "scheduled" and dashboard_mod._is_due(d)
    # email blanks that aren't the owner's job are fixed automatically
    store.add_drafts("alpha", "content", "r5", [{"kind": "newsletter", "title": "N2", "body": "Hi [CONFIRM: first name],\n\nNews.\n\n[CONFIRM: unsubscribe link]"}])
    a.get("/week")
    n2 = [d for d in store.list_drafts(client="alpha") if d["title"] == "N2"][0]
    assert n2["body"] == "Hi {first_name},\n\nNews."
    # another customer can't touch it
    assert env["as"](env["bob"]).post(f"/week/{ids['Fall news']}", data={"action": "skip"}).status_code == 404


def test_jobs_wait_in_line_instead_of_being_refused(env):
    import threading
    import time
    from flask import g
    dash = env["app"]
    gate = threading.Event()
    with dash.app.test_request_context():
        g.admin, g.user = False, env["alice"]
        first = dash._start_job("first", lambda log: gate.wait(5), "/")
        g.user = env["bob"]
        second = dash._start_job("second", lambda log: log("ran"), "/")
        g.user = env["alice"]  # one active job per customer, so a double click can't pile up paid work
        with pytest.raises(Exception) as e:
            dash._start_job("again", lambda log: None, "/")
        assert getattr(e.value, "code", None) == 409
    for _ in range(50):
        if dash._jobs[first]["status"] == "running":
            break
        time.sleep(0.02)
    assert dash._jobs[second]["status"] == "queued"
    page = env["as"](env["bob"]).get(f"/job/{second}").get_data(as_text=True)
    assert "Waiting in line" in page
    gate.set()
    for _ in range(100):
        if dash._jobs[second]["status"] == "done":
            break
        time.sleep(0.02)
    assert dash._jobs[first]["status"] == "done" and dash._jobs[second]["status"] == "done"
    assert dash._jobs[second]["log"] == ["ran"]


def test_weekly_autopilot_writes_then_emails_once(env, monkeypatch):
    from datetime import datetime
    sent, ran = [], []
    monkeypatch.setattr(mailer, "send_system", lambda to, subject, text, html="": sent.append((to, subject)) or True)
    def fake_run(slugs, agents, log=print):
        ran.append((tuple(slugs), tuple(agents)))
        store.add_drafts(slugs[0], "content", "auto", [{"kind": "linkedin_post", "title": "NEW", "body": "new body"}])
    monkeypatch.setattr(dashboard_mod, "run_agents", fake_run)
    monday = datetime(2030, 1, 7, 8, 0)            # a Monday, after 7am
    # alice owns alpha; no runs yet, so autopilot waits for her first batch
    assert dashboard_mod.run_due_autopilot(monday) == 0 and not ran
    store.add_run("r-old", ["alpha"], ["content"], 0, [], {"cost_usd": 0})
    with store.connect() as c:
        c.execute("UPDATE runs SET created_at = '2030-01-01T09:00:00' WHERE run_id = 'r-old'")
    b = brands.load("alpha")
    (b.folder / "autopilot.json").unlink(missing_ok=True)
    assert dashboard_mod.run_due_autopilot(monday) == 1
    assert ran == [(("alpha",), tuple(dashboard_mod.customer_agents()))] and "ads" not in ran[0][1]
    assert sent[-1] == ("alice@a.com", "Your marketing for this week is ready")
    assert dashboard_mod.run_due_autopilot(monday) == 0  # once per week, never a loop
    # behind: lots waiting -> a reminder, no new spend
    store.add_drafts("alpha", "content", "x", [{"kind": "linkedin_post", "title": f"T{i}", "body": "b"} for i in range(8)])
    ran.clear()
    assert dashboard_mod.run_due_autopilot(datetime(2030, 1, 14, 8, 0)) == 1
    assert not ran and sent[-1][1].endswith("posts ready for your OK")


def test_weekly_autopilot_counts_only_new_drafts_and_stays_quiet_when_nothing_was_written(env, monkeypatch):
    """The Monday note said "We wrote 2 new things" when every writer failed and the 2 were last week's
    leftovers (and "We wrote 0 new things" with none). Now it counts only this run's drafts, and sends
    nothing when the run wrote nothing."""
    from datetime import datetime
    sent, add = [], []
    monkeypatch.setattr(mailer, "send_system", lambda to, subject, text, html="": sent.append((subject, text)) or True)
    def fake_run(slugs, agents, log=print):
        if add:
            store.add_drafts(slugs[0], "content", "auto", [{"kind": "linkedin_post", "title": f"N{i}", "body": "b"} for i in range(add[0])])
        return {"drafts": add[0] if add else 0, "failures": [] if add else [f"{slugs[0]}/content: TimeoutError: slow"]}
    monkeypatch.setattr(dashboard_mod, "run_agents", fake_run)
    store.add_run("r-old", ["alpha"], ["content"], 0, [], {"cost_usd": 0})
    with store.connect() as c:
        c.execute("UPDATE runs SET created_at = '2030-01-01T09:00:00' WHERE run_id = 'r-old'")
    store.add_drafts("alpha", "content", "old", [{"kind": "linkedin_post", "title": f"OLD{i}", "body": "b"} for i in range(2)])
    b = brands.load("alpha")
    (b.folder / "autopilot.json").unlink(missing_ok=True)
    # every writer failed: no "ready" note, and the reason is kept
    assert dashboard_mod.run_due_autopilot(datetime(2030, 1, 7, 8, 0)) == 0
    assert sent == []
    assert dashboard_mod._autopilot_state(b)["last_result"].startswith("failed: alpha/content: TimeoutError")
    # next week 3 new drafts on top of the 2 leftovers: the note says 3, not 5
    add.append(3)
    assert dashboard_mod.run_due_autopilot(datetime(2030, 1, 14, 8, 0)) == 1
    assert sent[-1][0] == "Your marketing for this week is ready" and "We wrote 3 new things" in sent[-1][1]


def test_weekly_reminder_subject_names_what_is_waiting():
    # A mix of emails and website fixes used to be called "posts" in the subject.
    assert dashboard_mod._ready_subject(["social"] * 6) == "You have 6 posts ready for your OK"
    assert dashboard_mod._ready_subject(["email"] * 7) == "You have 7 emails ready for your OK"
    assert dashboard_mod._ready_subject(["website"] * 6) == "You have 6 website fixes ready for your OK"
    assert dashboard_mod._ready_subject(["social", "email", "website"] * 2) == "You have 6 things ready for your OK"
    assert dashboard_mod._ready_subject(["email"]) == "You have 1 email ready for your OK"


def test_free_check_details_carry_into_signup_and_setup(env, monkeypatch):
    from marketing_ai import free_check
    monkeypatch.setattr(free_check, "spawn", lambda cid: None)
    cid = free_check.create({"url": "https://joesplumbing.com", "business_name": "Joe's Plumbing", "city": "Arlington, TX",
                             "business_type": "plumber"}, "1.2.3.4", {})
    c = env["as"](None)
    c.post(f"/free-check/{cid}", data={"email": "joe@joesplumbing.com"})
    assert 'value="joe@joesplumbing.com"' in c.get("/signup").get_data(as_text=True)
    # once signed in with a plan and no business yet, setup is filled in too
    u = accounts.create_unverified("joe@joesplumbing.com", "joe long password")
    accounts.update_user(u["id"], email_verified=1, subscription_status="comped")
    c.post("/login", data={"email": "joe@joesplumbing.com", "password": "joe long password"})
    page = c.get("/onboard").get_data(as_text=True)
    assert 'value="https://joesplumbing.com"' in page and 'value="Arlington, TX"' in page


def test_every_main_page_renders(env):
    boss, alice = env["as"](env["boss"]), env["as"](env["alice"])
    for path in ("/", "/drafts", "/scheduled", "/onboard", "/check", "/billing", "/admin/test-account", "/client/alpha", "/client/alpha/voice"):
        assert boss.get(path).status_code == 200, path
    for path in ("/", "/week", "/billing", "/client/alpha/voice"):
        assert alice.get(path).status_code == 200, path
    anon = env["as"](None)
    for path in ("/login", "/signup", "/forgot", "/free-check"):
        assert anon.get(path).status_code == 200, path


CUSTOMER_PAGES = ["/", "/week", "/billing", "/scheduled", "/client/alpha", "/client/alpha/voice"]
JARGON = re.compile(r"\b(agents?|GEO|LLMs?)\b", re.IGNORECASE)


def _visible_text(page):
    import html
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    page = re.sub(r"(?s)<!--.*?-->", " ", page)
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


@pytest.mark.parametrize("path", CUSTOMER_PAGES)
def test_customer_pages_load_without_ai_jargon(env, path):
    r = env["as"](env["alice"]).get(path)
    assert r.status_code == 200, path
    words = JARGON.findall(_visible_text(r.get_data(as_text=True)))
    assert not words, f"{path} shows AI jargon to customers: {sorted(set(words))}"


def test_jargon_check_catches_visible_words_only():
    assert JARGON.findall(_visible_text("<p>Your visibility agent ran</p>"))
    assert not JARGON.findall(_visible_text('<div class="agent-card"><script>var agent=1</script>Ready for your OK</div>'))


def test_site_check_report_names_the_ai_that_was_really_asked(env, monkeypatch):
    from marketing_ai import check as site_check, geo, site_audit
    monkeypatch.setattr(site_check, "CHECKS_DIR", config.DATA_DIR / "checks")
    monkeypatch.setattr(site_audit, "audit", lambda url: {
        "url": "https://joesac.com/", "https": True, "title_length": 30, "meta_description_length": 0,
        "h1": ["Joe's AC"], "h2": [], "word_count": 120, "internal_links": 2, "images": 0, "images_missing_alt": 0,
        "schema_types": [], "sitemap_found": False, "llms_txt_found": False, "robots_txt_found": True,
        "ai_crawlers_blocked": []})
    monkeypatch.setattr(geo, "ask_assistants", lambda brand: [
        {"platform": geo.CORE_PLATFORM, "query": q, "answer": "Try Cool Breeze HVAC", "sources": [],
         "mentioned": False, "businesses": ["Cool Breeze HVAC"]} for q in brand.get("geo_queries")])
    check_id = site_check.run("https://joesac.com", "Joe's AC", ["Best AC repair in Fort Worth?"], log=lambda m: None)
    page = env["as"](env["boss"]).get(f"/check/{check_id}").get_data(as_text=True)
    assert "What AI said" in page and geo.CORE_PLATFORM in page
    assert "Claude with live web search" not in page  # only ChatGPT models are asked today


def test_website_needs_no_https():
    w = dashboard_mod.website
    assert w("joesplumbing.com") == "https://joesplumbing.com"
    assert w("  www.joes.com/ ") == "https://www.joes.com"
    assert w("http://joes.com") == "http://joes.com"
    assert w("HTTPS://Joes.com") == "HTTPS://Joes.com"


def test_leftover_test_plan_is_cleared(env, monkeypatch):
    from marketing_ai import billing
    class Missing(Exception):
        code = "resource_missing"
    def boom(*a, **k):
        raise Missing("No such customer: 'cus_test'")
    monkeypatch.setattr(billing, "portal_url", boom)
    accounts.update_user(env["alice"]["id"], stripe_customer_id="cus_test", subscription_id="sub_test", subscription_status="trialing")
    env["as"](env["alice"]).post("/billing/portal")
    u = accounts.get_user(env["alice"]["id"])
    assert not u["stripe_customer_id"] and not u["subscription_id"] and u["subscription_status"] == ""


def test_week_screen_shows_send_times_in_plain_words(env):
    """The owner's week screen read "Goes out 2030-01-02 at 09:00" and "Emailed 2030-01-03"."""
    f = dashboard_mod._plain_when
    assert f("2030-01-02T09:00") == "Wed, Jan 2, 2030 at 9:00 AM"
    assert f("2030-01-02T00:05") == "Wed, Jan 2, 2030 at 12:05 AM"
    assert f("2030-01-02T13:30:00") == "Wed, Jan 2, 2030 at 1:30 PM"
    assert f("2030-01-03T12:00:00.123456", False) == "Thu, Jan 3, 2030"
    this_year = dashboard_mod.datetime.now().year
    assert f(f"{this_year}-06-05T12:00") == f"{dashboard_mod.datetime(this_year, 6, 5):%a}, Jun 5 at 12:00 PM"
    assert f("soon") == "soon" and f(None) == ""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r9", [{"kind": "newsletter", "title": "Winter news", "body": "Hi {first_name}"},
                                                {"kind": "newsletter", "title": "Fall recap", "body": "Hi {first_name}"}])
    ids = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    store.update(ids["Winter news"], status="approved")
    store.schedule(ids["Winter news"], "2030-01-02T09:00")
    store.update(ids["Fall recap"], status="posted")
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET sent_at = ? WHERE id = ?", ("2030-01-03T10:15:00", ids["Fall recap"]))
    page = a.get("/week").get_data(as_text=True)
    assert "Goes out Wed, Jan 2, 2030 at 9:00 AM" in page and "2030-01-02 at 09:00" not in page
    assert "Emailed Thu, Jan 3, 2030" in page and "2030-01-03" not in page


def test_home_score_change_date_in_plain_words(env):
    """The owner's home screen read "Up 12 since 2030-01-02." under the AI score."""
    a = env["as"](env["alice"])
    store.add_geo_snapshot("alpha", {"score": 30, "answers": [], "groups": {}})
    store.add_geo_snapshot("alpha", {"score": 42, "answers": [], "groups": {}})
    with store.connect() as conn:
        conn.execute("UPDATE geo_snapshots SET created_at = ? WHERE client = ? AND score = 30",
                     ("2030-01-02T08:15:00", "alpha"))
    page = a.get("/client/alpha").get_data(as_text=True)
    assert "since Wed, Jan 2, 2030." in page and "since 2030-01-02" not in page
    assert "Up <b>12</b>" in page


def test_home_sending_soon_count_is_singular_for_one(env):
    """The owner's home screen tile read "1 emails sending soon" when one email was scheduled."""
    a = env["as"](env["alice"])
    text = lambda: " ".join(_visible_text(a.get("/client/alpha").get_data(as_text=True)).split())
    assert "0 emails sending soon" in text()
    store.update(env["ids"]["alpha"], status="approved")
    store.schedule(env["ids"]["alpha"], "2030-01-02T09:00")
    page = text()
    assert "1 email sending soon" in page and "1 emails" not in page


def test_home_next_batch_is_the_monday_autopilot(env):
    """Home said "Every Monday morning we write your new posts" but showed the next batch as a week after
    the last one, so a batch made on a Thursday read "Your next batch: Thursday" while autopilot wrote it Monday."""
    from datetime import datetime, timedelta
    f = dashboard_mod._next_autopilot
    assert f(datetime(2030, 1, 3, 15, 0)) == datetime(2030, 1, 7, 7, 0)    # Thursday -> next Monday 7am
    assert f(datetime(2030, 1, 7, 6, 59)) == datetime(2030, 1, 7, 7, 0)    # Monday before 7am -> that morning
    assert f(datetime(2030, 1, 7, 9, 0)) == datetime(2030, 1, 14, 7, 0)    # Monday after 7am -> next week
    a = env["as"](env["alice"])
    for d in store.list_drafts(client="alpha"):
        store.update(d["id"], status="posted")
    store.add_run("r-recent", ["alpha"], ["content"], 0, [], {"cost_usd": 0})
    last = datetime.now() - timedelta(days=1)
    with store.connect() as conn:
        conn.execute("UPDATE runs SET created_at = ? WHERE run_id = 'r-recent'", (last.isoformat(timespec="seconds"),))
    page = a.get("/client/alpha").get_data(as_text=True)
    nxt = f()
    assert "all caught up" in page
    assert f"Your next batch: <b>Monday, {nxt:%B} {nxt.day}</b>" in page
    old = last + timedelta(days=7)
    if old.date() != nxt.date():
        assert f"{old:%A, %B} {old.day}" not in page


def test_scheduled_page_day_headings_in_plain_words(env):
    """The scheduled page grouped sends under a raw "2030-01-02" heading."""
    c = env["as"](env["alice"])
    store.update(env["ids"]["alpha"], status="approved")
    store.schedule(env["ids"]["alpha"], "2030-01-02T09:00")
    page = c.get("/scheduled").get_data(as_text=True)
    assert "<h2>Wed, Jan 2, 2030</h2>" in page and "<h2>2030-01-02</h2>" not in page
    assert "Overdue" not in page


def test_scheduled_page_hides_mail_server_setup_from_owners(env):
    """Owners on the Calendar page saw "add your SMTP details to .env and set EMAIL_DRY_RUN=0"
    or the mail server's host name. That is setup text for the operator, not for customers."""
    owner = _visible_text(env["as"](env["alice"]).get("/scheduled").get_data(as_text=True))
    for word in ("SMTP", ".env", "EMAIL_DRY_RUN", "Dry run is on", "Live sending is on", "review queue", "drafts"):
        assert word not in owner, word
    assert "Things you OK on" in owner
    admin = env["as"](env["boss"]).get("/scheduled").get_data(as_text=True)
    assert "Dry run is on" in admin or "Live sending is on" in admin


def test_scheduled_page_sent_list_date_in_plain_words(env):
    """The Calendar page's "Recently sent or posted" list showed owners a bare "01-03"."""
    a = env["as"](env["alice"])
    store.update(env["ids"]["alpha"], status="posted")
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET sent_at = ? WHERE id = ?", ("2030-01-03T10:15:00", env["ids"]["alpha"]))
    page = a.get("/scheduled").get_data(as_text=True)
    assert "Recently sent or posted" in page
    assert '>Jan 3<small class="yr">2030</small></span>' in page and ">01-03<" not in page
    assert 'title="Thu, Jan 3, 2030"' in page


def test_scheduled_page_sent_list_shows_the_year_only_when_not_this_year(env):
    """From Jan 1 the Calendar page's sent list showed last year's "Dec 18" with no year, so it read
    as this year's. Now a year line shows under the date for other years, and not for this year."""
    f = dashboard_mod._other_year
    this_year = dashboard_mod.datetime.now().year
    assert f(f"{this_year - 1}-12-18T10:15:00") == str(this_year - 1)
    assert f(f"{this_year}-01-01T00:05") == ""
    assert f("soon") == "" and f(None) == ""
    a = env["as"](env["alice"])
    store.update(env["ids"]["alpha"], status="posted")
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET sent_at = ? WHERE id = ?", (f"{this_year - 1}-12-18T10:15:00", env["ids"]["alpha"]))
    page = a.get("/scheduled").get_data(as_text=True)
    assert f'>Dec 18<small class="yr">{this_year - 1}</small></span>' in page
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET sent_at = ? WHERE id = ?", (f"{this_year}-01-01T09:00:00", env["ids"]["alpha"]))
    page = a.get("/scheduled").get_data(as_text=True)
    assert ">Jan 1</span>" in page and 'class="yr"' not in page


def test_scheduled_page_sent_list_plain_words_for_owners(env):
    """Owners on the Calendar page's sent list saw mail-server wording like "dry run, saved to 1 of 1"
    next to a "Done" pill, which read as if the email went out. Now plain words, admin view unchanged."""
    a = env["as"](env["alice"])
    did = env["ids"]["alpha"]
    store.update(did, status="posted")
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET sent_at = ?, send_log = ? WHERE id = ?",
                     ("2030-01-03T10:15:00", '{"mode": "dry run", "sent": 1, "recipients": 1, "failed": []}', did))
    page = _visible_text(a.get("/scheduled").get_data(as_text=True))
    assert "dry run" not in page and "Done" not in page
    assert "Not emailed. Sending isn't switched on yet" in page and "Not sent" in page
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET send_log = ? WHERE id = ?",
                     ('{"mode": "resend api", "sent": 3, "recipients": 3, "failed": []}', did))
    page = _visible_text(a.get("/scheduled").get_data(as_text=True))
    assert "Emailed to 3 of 3 people" in page and "resend" not in page.lower() and "Done" in page
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET send_log = '{}' WHERE id = ?", (did,))
    assert "You marked this as posted" in _visible_text(a.get("/scheduled").get_data(as_text=True))
    admin = env["as"](env["boss"]).get("/scheduled").get_data(as_text=True)
    assert "marked posted by hand" in admin


def test_home_score_breakdown_in_plain_words_for_owners(env):
    """The owner's "See how the score is worked out" list read like a web developer's checklist
    ("Business schema on homepage", "Clear H1 heading", "Title and meta description"). Owners now get
    plain labels, with the technical name kept in brackets where they may need to tell a web person."""
    from marketing_ai import geo
    audit = {"url": "https://alpha.example/", "https": True, "title_length": 30, "meta_description_length": 80,
             "h1": ["Alpha"], "h2": [], "word_count": 600, "internal_links": 12, "images": 0, "images_missing_alt": 0,
             "schema_types": [], "sitemap_found": True, "llms_txt_found": False, "robots_txt_found": True,
             "ai_crawlers_blocked": []}
    b = brands.load("alpha")
    store.add_geo_snapshot("alpha", geo.score(b, audit, []))
    owner = _visible_text(env["as"](env["alice"]).get("/client/alpha").get_data(as_text=True))
    assert "See how the score is worked out" in owner
    for old in ("Business schema on homepage", "Clear H1 heading", "Title and meta description", "Internal links (10+)"):
        assert old not in owner, old
    for new in ("Your business details marked up for Google and AI apps (schema)", "A clear main heading on your homepage",
                "A page title and search summary", "Links between your own pages (10 or more)",
                "A short guide to your site for AI apps (llms.txt)", "AI apps are allowed to read your site"):
        assert new in owner, new
    admin = env["as"](env["boss"]).get("/client/alpha").get_data(as_text=True)
    assert "Business schema on homepage" in admin  # admin view unchanged
    f = dashboard_mod._owner_label
    assert f("Recommended in 1 of 3 tracked AI questions") == "Recommended in 1 of 3 tracked AI questions"
    assert f(None) == ""


def test_week_send_later_refuses_a_time_already_gone(env):
    """Picking a past day under "or pick a day" saved it as is, so the email went out at once while the
    owner read "Done. It goes to your list Friday, December 18 ..."."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r-past", [{"kind": "newsletter", "title": "Past news", "body": "Hi {first_name}"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Past news"][0]["id"]
    a.post("/client/alpha/email", data={"contacts": "pat@x.com, Pat", "reply_to": "alice@a.com", "mailing_address": "1 Main St"})
    r = a.post(f"/week/{did}", data={"action": "send", "later": "1", "when": "2020-01-02T09:00"}, follow_redirects=True)
    page = r.get_data(as_text=True)
    assert "That time has already passed" in page and "It goes to your list" not in page
    d = store.get(did)
    assert d["status"] == "pending" and not d.get("scheduled_for")
    # a future day still works, and Send it now is unchanged
    a.post(f"/week/{did}", data={"action": "send", "later": "1", "when": "2030-01-02T09:00"})
    assert store.get(did)["scheduled_for"] == "2030-01-02T09:00"
    a.post(f"/week/{did}", data={"action": "send"})
    assert dashboard_mod._is_due(store.get(did))


def test_billing_dates_in_plain_words(env):
    # The plan card showed machine dates, "Trial ends 2030-01-02." Owners now read the day in words.
    accounts.update_user(env["carol"]["id"], stripe_customer_id="cus_carol", subscription_id="sub_1",
                         subscription_status="trialing", plan="monthly",
                         trial_end="2030-01-02T08:00:00+00:00", current_period_end="2030-01-02T08:00:00+00:00")
    page = env["as"](accounts.get_user(env["carol"]["id"])).get("/billing").get_data(as_text=True)
    assert "Trial ends</dt><dd>Wed, Jan 2, 2030. Your card is charged then" in page
    assert "Renews</dt><dd>Wed, Jan 2, 2030</dd>" in page
    assert "2030-01-02" not in page


def test_owner_setup_screen_shows_what_setup_really_does(env, monkeypatch):
    # Setting up a business reads the site and writes a plan. It writes no posts and asks no AI apps yet,
    # so the owner's waiting screen must not say it does, and must not show the admin "Onboard <url>" title.
    import threading
    import time
    dash = env["app"]
    gate = threading.Event()
    monkeypatch.setattr(dash.onboarding, "onboard", lambda *a, **k: gate.wait(5) and "dave-shop")
    u = accounts.get_or_create("dave@d.com")
    accounts.update_user(u["id"], subscription_status="active", subscription_id="sub_dav")
    c = env["as"](accounts.get_user(u["id"]))
    r = c.post("/onboard", data={"url": "https://daves-shop.example"})
    assert r.status_code == 302 and "/job/" in r.headers["Location"]
    job_id = r.headers["Location"].rsplit("/", 1)[-1]
    for _ in range(50):
        if dash._jobs[job_id]["status"] == "running":
            break
        time.sleep(0.02)
    page = c.get(f"/job/{job_id}").get_data(as_text=True)
    gate.set()
    assert "Setting up your business" in page
    assert "Onboard" not in page and "daves-shop.example" not in page
    assert "Reading your website" in page and "Looking up businesses you compete with" in page
    assert "Writing your social posts" not in page and "whether they recommend you" not in page
    assert "Everything will be on This week" not in page
    assert "Your home screen will be ready" in page


def test_voice_page_keeps_a_short_paste(env):
    # Before, a paste under the word minimum was wiped and the box showed the old saved samples.
    page = env["as"](env["alice"]).post("/client/alpha/voice", data={"samples": "My own short note about our shop."})
    text = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "My own short note about our shop." in text and "Paste at least" in text


def test_voice_page_hides_server_settings_from_owners(env, monkeypatch):
    from marketing_ai import llm, voice

    def boom(b, samples):
        raise llm.AgentError("Azure turned down the AI key. Check AZURE_OPENAI_API_KEY in the server settings.")
    monkeypatch.setattr(voice, "learn", boom)
    owner = env["as"](env["alice"]).post("/client/alpha/voice", data={"samples": "Words I wrote myself."}).get_data(as_text=True)
    assert "AZURE" not in owner and "Azure" not in owner
    assert "couldn&#39;t read your writing just now" in owner and "Words I wrote myself." in owner
    boss = env["as"](env["boss"]).post("/client/alpha/voice", data={"samples": "Words."}).get_data(as_text=True)
    assert "AZURE_OPENAI_API_KEY" in boss


def test_home_score_breakdown_findings_in_plain_words_for_owners(env):
    """Next to each score line, the owner's home screen showed shorthand like "title 45 chars, meta 0 chars"
    and "3 of 12 missing". Owners now read what was found in plain words. The admin view is unchanged."""
    from marketing_ai import geo
    audit = {"url": "https://alpha.example/", "https": True, "title_length": 45, "meta_description_length": 0,
             "h1": ["Alpha"], "h2": [], "word_count": 600, "internal_links": 12, "images": 12, "images_missing_alt": 3,
             "schema_types": [], "sitemap_found": True, "llms_txt_found": False, "robots_txt_found": True,
             "ai_crawlers_blocked": ["GPTBot"]}
    store.add_geo_snapshot("alpha", geo.score(brands.load("alpha"), audit, []))
    owner = _visible_text(env["as"](env["alice"]).get("/client/alpha").get_data(as_text=True))
    assert "chars" not in owner and "3 of 12 missing" not in owner
    for new in ("Title is 45 characters, no search summary", "3 of 12 pictures not described", "Blocked for GPTBot"):
        assert new in owner, new
    admin = env["as"](env["boss"]).get("/client/alpha").get_data(as_text=True)
    assert "title 45 chars, meta 0 chars" in admin  # admin view unchanged
    f = dashboard_mod._owner_measured
    assert f("title 0 chars, meta 120 chars") == "No page title, search summary is 120 characters"
    # one character is singular, was "Title is 1 characters"
    assert f("title 1 chars, meta 1 chars") == "Title is 1 character, search summary is 1 character"
    assert f("title 11 chars, meta 0 chars") == "Title is 11 characters, no search summary"
    assert f("0 of 4 missing") == "All 4 pictures described"
    assert f("0 of 1 missing") == "Your 1 picture is described"  # was "All 1 described"
    assert f("1 of 1 missing") == "1 of 1 picture not described"
    assert f("0 of 0 missing") == "No pictures on your homepage"
    assert f("600 words") == "600 words" and f(None) == ""
    assert f("1 words") == "1 word" and f("1 links") == "1 link" and f("11 links") == "11 links"


def test_score_says_one_link_and_one_word_not_one_links(env):
    """A homepage with one internal link read "1 links" on the score breakdown, and one word "1 words"."""
    from marketing_ai import geo
    audit = {"url": "https://x.example", "title_length": 30, "meta_description_length": 80, "h1": ["X"], "h2": [],
             "word_count": 1, "internal_links": 1, "images": 0, "images_missing_alt": 0}
    found = {s["label"]: s["measured"] for g in geo.score(brands.load("alpha"), audit, [])["groups"].values()
             for s in g["signals"]}
    assert found["Internal links (10+)"] == "1 link" and found["Enough text for AI to quote (500+ words)"] == "1 word"
    audit.update(word_count=600, internal_links=0)
    found = {s["label"]: s["measured"] for g in geo.score(brands.load("alpha"), audit, [])["groups"].values()
             for s in g["signals"]}
    assert found["Internal links (10+)"] == "0 links" and found["Enough text for AI to quote (500+ words)"] == "600 words"


def test_score_says_one_tracked_question_not_one_questions(env):
    """A site check or client with one tracked question read "Recommended in 0 of 1 tracked AI questions"."""
    from marketing_ai import geo
    audit = {"url": "https://x.example", "title_length": 30, "meta_description_length": 80, "h1": ["X"], "h2": [],
             "word_count": 600, "internal_links": 12, "images": 0, "images_missing_alt": 0}
    one = [{"platform": geo.CORE_PLATFORM, "query": "Best x?", "mentioned": False}]
    label = geo.score(brands.load("alpha"), audit, one)["groups"]["AI visibility"]["signals"][0]["label"]
    assert label == "Recommended in 0 of 1 tracked AI question"
    label = geo.score(brands.load("alpha"), audit, one * 3)["groups"]["AI visibility"]["signals"][0]["label"]
    assert label == "Recommended in 0 of 3 tracked AI questions"
    f = dashboard_mod._owner_label  # scores saved before the fix
    assert f("Recommended in 1 of 1 tracked AI questions") == "Recommended in 1 of 1 tracked AI question"
    assert f("Recommended in 1 of 11 tracked AI questions") == "Recommended in 1 of 11 tracked AI questions"


def test_week_test_email_tells_the_truth_when_it_fails(env, monkeypatch):
    """A Resend failure comes back in the log, not as an error, so the week screen told the owner
    "Test sent ... Check your inbox." for a test that never left. Mail server errors were shown raw."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r9", [{"kind": "newsletter", "title": "Winter news", "body": "Hi {first_name}"}])
    did = store.list_drafts(client="alpha")[0]["id"]

    def send(log=None, exc=None):
        def fake(*args, **kwargs):
            if exc:
                raise exc
            return log
        monkeypatch.setattr(dashboard_mod.mailer, "send_test", fake)
        return a.post(f"/week/{did}", data={"action": "test", "test_to": "me@example.com"},
                      follow_redirects=True).get_data(as_text=True)

    page = send({"mode": "resend api", "sent": 0, "failed": ["me@example.com: Resend said 403: domain not verified"]})
    assert "The test didn&#39;t send. Check the address" in page and "Test sent" not in page and "Resend said" not in page
    page = send(exc=dashboard_mod.mailer.smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted"))
    assert "The test didn&#39;t send. Check the address" in page and "535" not in page and "Password not accepted" not in page
    page = send(exc=ValueError("Enter a valid email address for the test."))
    assert "Enter a valid email address for the test." in page
    page = send({"mode": "resend api", "sent": 1, "failed": []})
    assert "Test sent to me@example.com. Check your inbox." in page
    page = send({"mode": "dry run", "sent": 1, "failed": [], "where": "/tmp/outbox"})
    assert "Sending isn&#39;t switched on yet" in page and "/tmp/outbox" not in page


def test_scheduled_page_hides_mail_server_errors_from_owners(env, monkeypatch):
    """A scheduled email that failed at the mail server showed owners the raw error on the Calendar
    page, like "Resend said 403: {...}". Owners now read plain words. Admins still see the detail,
    and our own rule messages (ValueError) still show as written."""
    from marketing_ai import mailer
    dash, i = env["app"], env["ids"]["alpha"]
    monkeypatch.setattr(mailer, "is_email", lambda d: True)

    def boom(d, b):
        raise RuntimeError('Resend said 403: {"name":"validation_error"}')
    monkeypatch.setattr(mailer, "send_draft", boom)
    store.update(i, status="approved")
    store.schedule(i, "2020-01-01T09:00")
    dash.send_due_now()
    owner = env["as"](env["alice"]).get("/scheduled").get_data(as_text=True)
    assert "Didn't go out" in owner and "Resend said" not in owner and "403" not in owner
    assert dash.OWNER_SEND_ERROR in owner
    admin = env["as"](env["boss"]).get("/scheduled").get_data(as_text=True)
    assert "Resend said 403" in admin

    def rule(d, b):
        raise ValueError("Add a mailing address in email settings before sending.")
    monkeypatch.setattr(mailer, "send_draft", rule)
    store.update(i, status="approved")
    store.schedule(i, "2020-01-01T09:00")
    dash.send_due_now()
    owner = env["as"](env["alice"]).get("/scheduled").get_data(as_text=True)
    assert "Add a mailing address in email settings before sending." in owner
    assert dash.OWNER_SEND_ERROR not in owner


def test_owner_doc_page_says_what_it_is_in_plain_words(env, tmp_path):
    """Owners open these pages from "What we know about you" on their home screen, but the page
    was labelled "Context doc", AI builder wording. Owners now see the same plain heading they
    clicked. Admins keep the old label."""
    docs = tmp_path / "clients" / "alpha" / "docs"
    docs.mkdir()
    (docs / "1_product_info.md").write_text("# Product info\n\nWe fix AC units.", encoding="utf-8")
    owner = env["as"](env["alice"]).get("/client/alpha/doc/1_product_info")
    assert owner.status_code == 200
    page = owner.get_data(as_text=True)
    assert "What we know about you" in page and "Context doc" not in page and "Product Info" in page
    assert env["as"](env["bob"]).get("/client/alpha/doc/1_product_info").status_code == 404
    admin = env["as"](env["boss"]).get("/client/alpha/doc/1_product_info").get_data(as_text=True)
    assert "Context doc" in admin


def test_wait_messages_use_plain_dates(env, monkeypatch):
    """The once-a-week batch and once-a-day check messages showed "December 07" and "09:05 AM"."""
    monkeypatch.setattr(dashboard_mod, "_next_allowed", lambda *a: datetime(2030, 12, 7, 9, 5))
    c = env["as"](env["alice"])
    msgs = []
    for path in ("/client/alpha/run", "/client/alpha/check-now"):
        c.post(path, data={"agents": "content"})
        with c.session_transaction() as s:
            msgs += [m for _, m in s.pop("_flashes", [])]
    assert "The next one opens Sat, Dec 7, 2030." in msgs[0]
    assert "Next one opens Sat, Dec 7, 2030 at 9:05 AM." in msgs[1]
    assert not any(" 07" in m or "09:05" in m for m in msgs)


def test_filling_a_blank_names_the_other_cards_it_filled(env):
    """The fill message called every other card a "post", even emails and website fixes."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "f1", [{"kind": "instagram_post", "title": "IG", "body": "Call [CONFIRM: phone]"},
                                                {"kind": "newsletter", "title": "News", "body": "Hi {first_name}, call [CONFIRM: phone]"}])
    ids = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    msg = a.post(f"/week/{ids['IG']}", data={"action": "fill", "blank0": "817-555-0100"}, follow_redirects=True).get_data(as_text=True)
    assert "1 other email" in msg and "other post" not in msg
    assert store.get(ids["News"])["body"].endswith("call 817-555-0100")
    # only this card had the blank: no "also filled" line
    store.add_drafts("alpha", "content", "f2", [{"kind": "linkedin_post", "title": "LI", "body": "Open [CONFIRM: what days you are open]"}])
    li = [d for d in store.list_drafts(client="alpha") if d["title"] == "LI"][0]["id"]
    msg = a.post(f"/week/{li}", data={"action": "fill", "blank0": "Mon to Fri"}, follow_redirects=True).get_data(as_text=True)
    assert "Filled in." in msg and "We also filled" not in msg


def test_other_cards_wording():
    from marketing_ai.dashboard import _other_cards
    assert _other_cards(["social"]) == "1 other post"
    assert _other_cards(["email", "email"]) == "2 other emails"
    assert _other_cards(["website"]) == "1 other website fix"
    assert _other_cards(["social", "email", "website"]) == "3 other things on this page"


def test_site_check_report_says_1_question_not_1_questions(env, monkeypatch):
    """The site report read "(1 questions)" for an FAQ page with one question."""
    from marketing_ai import check as site_check, geo, site_audit
    monkeypatch.setattr(site_check, "CHECKS_DIR", config.DATA_DIR / "checks")
    base = {"url": "https://joesac.com/", "https": True, "title_length": 30, "meta_description_length": 0,
            "h1": ["Joe's AC"], "h2": [], "word_count": 120, "internal_links": 2, "images": 0, "images_missing_alt": 0,
            "schema_types": [], "sitemap_found": False, "llms_txt_found": False, "robots_txt_found": True,
            "ai_crawlers_blocked": []}
    monkeypatch.setattr(geo, "ask_assistants", lambda brand: [])
    pages = []
    for extra in ({"faq_page": {"url": "https://joesac.com/faq", "found": True, "questions": 1, "faq_schema": False}},
                  {"faq_page": None, "homepage_questions": 1},
                  {"faq_page": {"url": "https://joesac.com/faq", "found": True, "questions": 4, "faq_schema": False}}):
        monkeypatch.setattr(site_audit, "audit", lambda url, extra=extra: {**base, **extra})
        check_id = site_check.run("https://joesac.com", "Joe's AC", [], log=lambda m: None)
        pages.append(env["as"](env["boss"]).get(f"/check/{check_id}").get_data(as_text=True))
    assert "(1 question" in pages[0] and "1 questions" not in pages[0]
    assert "</span> question on the homepage" in pages[1] and "questions on the homepage" not in pages[1]
    assert "(4 questions" in pages[2]


def test_weekly_tracking_card_says_1_question_not_1_questions(env):
    import yaml
    path = config.CLIENTS_DIR / "alpha" / "profile.yaml"
    data = yaml.safe_load(path.read_text())
    data["geo_queries"] = ["best HVAC company in Fort Worth"]
    path.write_text(yaml.safe_dump(data))
    page = env["as"](env["boss"]).get("/client/alpha").get_data(as_text=True)
    assert "per check (1 question)" in page and "1 questions" not in page


def test_home_lists_every_question_the_website_did_not_answer(env):
    """Home said "Your website didn't say (9)" but listed only the first 6, so the owner could never see the other 3."""
    import yaml
    path = config.CLIENTS_DIR / "alpha" / "profile.yaml"
    data = yaml.safe_load(path.read_text())
    asks = [f"Question number {i}?" for i in range(1, 10)]
    data["needs_confirmation"] = asks
    path.write_text(yaml.safe_dump(data))
    text = " ".join(_visible_text(env["as"](env["alice"]).get("/client/alpha").get_data(as_text=True)).split())
    assert "Your website didn't say (9)" in text
    assert all(q in text for q in asks)
    assert "Show 3 more" in text


def test_site_check_log_says_1_word_and_1_link_not_1_words(env, monkeypatch):
    """The admin site check log read "1 words, 1 internal links" for a tiny homepage."""
    from marketing_ai import check as site_check, geo, site_audit
    monkeypatch.setattr(site_check, "CHECKS_DIR", config.DATA_DIR / "checks")
    audit = {"url": "https://joesac.com/", "https": True, "title_length": 30, "meta_description_length": 0,
             "h1": ["Joe's AC"], "h2": [], "word_count": 1, "internal_links": 1, "images": 0, "images_missing_alt": 0,
             "schema_types": [], "sitemap_found": False, "llms_txt_found": False, "robots_txt_found": True,
             "ai_crawlers_blocked": [], "faq_page": None}
    monkeypatch.setattr(geo, "ask_assistants", lambda brand: [])
    lines = []
    for words, links in ((1, 1), (2, 0)):
        monkeypatch.setattr(site_audit, "audit", lambda url, w=words, l=links: {**audit, "word_count": w, "internal_links": l})
        site_check.run("https://joesac.com", "Joe's AC", [], log=lines.append)
    assert "Read the homepage: 1 word, 1 internal link" in lines
    assert "Read the homepage: 2 words, 0 internal links" in lines


def test_setup_log_says_read_1_page_and_kept_1_fact(monkeypatch):
    """Setting up a one-page site logged "Read 1 pages" and "Kept 1 facts"."""
    from marketing_ai import onboard as onboarding

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    monkeypatch.setattr(onboarding.site_audit, "crawl",
                        lambda url: [{"url": "https://joesac.com/", "title": "Joe's AC", "text": "AC repair in Fort Worth."}])
    facts = {k: [] for k in ("description", "phone", "hours", "address", "services", "service_area",
                             "differentiators", "offers", "audience_clues")}
    facts["description"] = [{"value": "AC repair", "quote": "AC repair", "page_url": "https://joesac.com/"}]
    monkeypatch.setattr(onboarding.llm, "structured", lambda *a, **k: facts)
    monkeypatch.setattr(onboarding.llm, "research", stop)
    lines = []
    try:
        onboarding.onboard("https://joesac.com", slug="joes-ac", log=lines.append)
    except Exception:
        pass  # stops at the competitor lookup, after the lines under test
    assert "Read 1 page" in lines
    assert any(l.startswith("Kept 1 fact with verified quotes") for l in lines), lines


def test_run_agents_log_says_1_draft_and_1_client(monkeypatch):
    """A one-agent run for one client logged "1 agent jobs across 1 client(s)" and "1 drafts"."""
    from marketing_ai import run as run_mod

    class FakeBrand:
        slug = "one"

    monkeypatch.setattr(run_mod.brands, "load", lambda s: FakeBrand())
    monkeypatch.setattr(run_mod, "_run_one", lambda b, a, rid: (b.slug, a, 1, None))
    monkeypatch.setattr(run_mod.store, "add_run", lambda *a, **k: None)
    lines = []
    result = run_mod.run_agents(["one"], ["content"], log=lines.append)
    assert result["drafts"] == 1
    text = "\n".join(lines)
    assert "1 agent job across 1 client" in text and "client(s)" not in text
    assert "one/content: 1 draft" in text and "1 drafts" not in text

    lines.clear()
    monkeypatch.setattr(run_mod, "_run_one", lambda b, a, rid: (b.slug, a, 3, None))
    run_mod.run_agents(["one"], ["content", "social"], log=lines.append)
    text = "\n".join(lines)
    assert "2 agent jobs across 1 client" in text and "3 drafts" in text


def test_tracking_saved_message_says_any_minute_now_when_a_check_is_owed(env, monkeypatch):
    """Saving tracking with a check already owed said "Next check <today> at <this hour>", a time
    already gone, while the tracking card said "any minute now". Days were also padded ("Dec 03")."""
    from marketing_ai import tracking
    c = env["as"](env["boss"])
    monkeypatch.setattr(tracking, "is_due", lambda b, now=None: True)
    page = c.post("/client/alpha/tracking", data={"enabled": "1", "weekday": "0", "hour": "9"},
                  follow_redirects=True).get_data(as_text=True)
    assert "Next check any minute now," in page
    monkeypatch.setattr(tracking, "is_due", lambda b, now=None: False)
    monkeypatch.setattr(tracking, "next_slot", lambda s, now=None: datetime(2027, 1, 4, 9, 0))
    page = c.post("/client/alpha/tracking", data={"enabled": "1", "weekday": "0", "hour": "9"},
                  follow_redirects=True).get_data(as_text=True)
    assert "Next check Mon Jan 4 at 9 AM," in page and "Jan 04" not in page


def test_filling_a_bare_confirm_blank_fills_it_on_this_card_only(env):
    """A bare "[CONFIRM]" (the LinkedIn and website writers are told to use it) showed a box, but the
    answer was saved under "missing detail" and never put in the draft, so it said "1 blank left" forever."""
    from marketing_ai import blanks
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "b1", [
        {"kind": "linkedin_post", "title": "LI", "body": "We started in [CONFIRM] and now serve [CONFIRM: ] towns."},
        {"kind": "instagram_post", "title": "IG", "body": "Our best seller is [CONFIRM]."}])
    ids = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    assert blanks.find(store.get(ids["LI"])["body"]) == ["missing detail", "missing detail 2"]
    msg = a.post(f"/week/{ids['LI']}", data={"action": "fill", "blank0": "2019", "blank1": "12"},
                 follow_redirects=True).get_data(as_text=True)
    assert store.get(ids["LI"])["body"] == "We started in 2019 and now serve 12 towns."
    assert "Filled in." in msg and "We also filled" not in msg
    # a bare blank on another card is a different question, so it is left for the owner
    assert store.get(ids["IG"])["body"] == "Our best seller is [CONFIRM]."
    assert not any(k.startswith("missing detail") for k in (brands.load("alpha").get("owner_answers") or {}))
    # one of two bare blanks filled leaves the other
    store.add_drafts("alpha", "content", "b2", [{"kind": "linkedin_post", "title": "LI2", "body": "A [CONFIRM] B [CONFIRM]"}])
    li2 = [d for d in store.list_drafts(client="alpha") if d["title"] == "LI2"][0]["id"]
    msg = a.post(f"/week/{li2}", data={"action": "fill", "blank0": "", "blank1": "two"}, follow_redirects=True).get_data(as_text=True)
    assert store.get(li2)["body"] == "A [CONFIRM] B two" and "1 blank left" in msg


def test_drafts_page_schedule_refuses_a_time_already_gone(env):
    """The drafts page saved a past time as is, so the draft was due at once while the page said
    "Scheduled for Thu Jan 02 at 09:00 AM". It now asks for a later time, like the week page."""
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "social", "r-past-sched", [{"kind": "linkedin_post", "title": "Past post", "body": "Hello"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Past post"][0]["id"]
    store.update(did, status="approved")
    page = a.post(f"/draft/{did}", data={"action": "schedule", "when": "2020-01-02T09:00"},
                  follow_redirects=True).get_data(as_text=True)
    assert "That time has already passed" in page and "Scheduled for" not in page
    d = store.get(did)
    assert d["status"] == "approved" and not d.get("scheduled_for")
    # a future time still schedules, with the day and hour unpadded
    page = a.post(f"/draft/{did}", data={"action": "schedule", "when": "2030-01-02T09:00"},
                  follow_redirects=True).get_data(as_text=True)
    assert "Scheduled for Wed, Jan 2, 2030 at 9:00 AM." in page
    assert store.get(did)["scheduled_for"] == "2030-01-02T09:00"


def test_browser_line_breaks_do_not_count_as_an_edit(env):
    """Browsers send a textarea's line breaks as \r\n. Drafts are saved with \n, so pressing Schedule
    on an approved multi-line draft read as an edit and sent it back to pending."""
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "social", "r-crlf", [{"kind": "linkedin_post", "title": "Two lines", "body": "Line one\nLine two"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Two lines"][0]["id"]
    store.update(did, status="approved")
    page = a.post(f"/draft/{did}", data={"action": "schedule", "when": "2030-01-02T09:00", "title": "Two lines",
                                         "body": "Line one\r\nLine two"}, follow_redirects=True).get_data(as_text=True)
    assert "Edited after approval" not in page and "Scheduled for" in page
    d = store.get(did)
    assert d["status"] == "scheduled" and d["body"] == "Line one\nLine two"
    # a real edit still sends it back for review, saved with plain \n
    a.post(f"/draft/{did}", data={"action": "posted", "title": "Two lines", "body": "Line one\r\nLine 2"})
    d = store.get(did)
    assert d["status"] == "pending" and d["body"] == "Line one\nLine 2"
    # the week page saves with \n too
    a.post(f"/week/{did}", data={"action": "save", "title": "Two lines", "body": "A\r\nB"})
    assert store.get(did)["body"] == "A\nB"


def test_slugify_keeps_accented_letters_and_drops_apostrophes():
    from marketing_ai import onboard
    assert onboard.slugify("Café Olé") == "cafe-ole"
    assert onboard.slugify("Crème Brûlée Bakery") == "creme-brulee-bakery"
    assert onboard.slugify("Señor Taco") == "senor-taco"
    assert onboard.slugify("Zoë\u2019s Kitchen") == "zoes-kitchen"
    assert onboard.slugify("Joe's Pizza & Subs") == "joes-pizza-subs"
    assert onboard.slugify("Smith & Sons Plumbing") == "smith-sons-plumbing"
    long = onboard.slugify("A" * 39 + " B")
    assert len(long) <= 40 and not long.endswith("-")


def test_week_dont_send_and_send_respect_an_email_already_out(env):
    """"Don't send" on a page loaded before the email went out moved a sent email back to the list, where
    it could go to everyone again. A second "Send" on a sent one said "Sending now" for nothing."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r-late", [{"kind": "newsletter", "title": "Late news", "body": "Hi {first_name}"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Late news"][0]["id"]
    a.post("/client/alpha/email", data={"contacts": "pat@x.com, Pat", "reply_to": "alice@a.com", "mailing_address": "1 Main St"})
    a.post(f"/week/{did}", data={"action": "send", "later": "1", "when": "2030-01-02T09:00"})
    assert store.get(did)["status"] == "scheduled"
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET status = 'sending' WHERE id = ?", (did,))
    page = a.post(f"/week/{did}", data={"action": "undo"}, follow_redirects=True).get_data(as_text=True)
    assert "going out to your list right now" in page and store.get(did)["status"] == "sending"
    store.mark_posted(did)
    page = a.post(f"/week/{did}", data={"action": "undo"}, follow_redirects=True).get_data(as_text=True)
    assert "already went out to your list" in page and store.get(did)["status"] == "posted"
    page = a.post(f"/week/{did}", data={"action": "send"}, follow_redirects=True).get_data(as_text=True)
    assert "This one already went out." in page and "Sending now" not in page
    assert store.get(did)["status"] == "posted"
    # "Don't send" before it goes still works, and so does Undo on a social post marked done
    store.add_drafts("alpha", "content", "r-late", [{"kind": "newsletter", "title": "Early news", "body": "Hi {first_name}"},
                                                   {"kind": "instagram_post", "title": "Done post", "body": "Hello"}])
    by = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    a.post(f"/week/{by['Early news']}", data={"action": "send", "later": "1", "when": "2030-01-02T09:00"})
    a.post(f"/week/{by['Early news']}", data={"action": "undo"})
    assert store.get(by["Early news"])["status"] == "pending"
    store.mark_posted(by["Done post"])
    a.post(f"/week/{by['Done post']}", data={"action": "undo"})
    assert store.get(by["Done post"])["status"] == "pending"


def test_week_skip_leaves_an_email_already_out_alone(env):
    """Skip on a page loaded before the email went out marked a sent email as skipped ("It won't come
    back"), so it dropped out of Done though the whole list already got it."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r-skip", [{"kind": "newsletter", "title": "Skip news", "body": "Hi {first_name}"},
                                                   {"kind": "newsletter", "title": "Skip early", "body": "Hi {first_name}"},
                                                   {"kind": "instagram_post", "title": "Skip post", "body": "Hello"}])
    by = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    did = by["Skip news"]
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET status = 'sending' WHERE id = ?", (did,))
    page = a.post(f"/week/{did}", data={"action": "skip"}, follow_redirects=True).get_data(as_text=True)
    assert "going out to your list right now" in page and "It won't come back" not in page
    assert store.get(did)["status"] == "sending"
    store.mark_posted(did)
    page = a.post(f"/week/{did}", data={"action": "skip"}, follow_redirects=True).get_data(as_text=True)
    assert "already went out to your list" in page and store.get(did)["status"] == "posted"
    # Skip before it goes still works, for emails and social posts
    a.post(f"/week/{by['Skip early']}", data={"action": "skip"})
    assert store.get(by["Skip early"])["status"] == "rejected"
    a.post(f"/week/{by['Skip post']}", data={"action": "skip"})
    assert store.get(by["Skip post"])["status"] == "rejected"


def test_week_save_leaves_an_email_already_out_alone(env):
    """Save changes on a page loaded before the email went out rewrote the sent email and said "Saved your
    changes.", so the owner thought the fix went out and Done showed words nobody got."""
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r-save", [{"kind": "newsletter", "title": "Save news", "body": "Old words"},
                                                   {"kind": "newsletter", "title": "Save early", "body": "Old words"},
                                                   {"kind": "instagram_post", "title": "Save post", "body": "Old words"}])
    by = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    did = by["Save news"]
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET status = 'sending' WHERE id = ?", (did,))
    page = a.post(f"/week/{did}", data={"action": "save", "title": "Save news", "body": "New words"},
                  follow_redirects=True).get_data(as_text=True)
    assert "going out to your list right now" in page and "Saved your changes" not in page
    assert store.get(did)["body"] == "Old words" and store.get(did)["status"] == "sending"
    store.mark_posted(did)
    page = a.post(f"/week/{did}", data={"action": "save", "title": "Save news", "body": "New words"},
                  follow_redirects=True).get_data(as_text=True)
    assert "already went out to your list" in page
    assert store.get(did)["body"] == "Old words" and store.get(did)["status"] == "posted"
    # Saving before it goes still works, for emails and social posts
    for t in ("Save early", "Save post"):
        page = a.post(f"/week/{by[t]}", data={"action": "save", "title": t, "body": "New words"},
                      follow_redirects=True).get_data(as_text=True)
        assert "Saved your changes" in page and store.get(by[t])["body"] == "New words"


def test_unique_slug_never_leaves_a_double_hyphen(env):
    """A long name cut at 36 characters for the number could end on a hyphen, so the second business
    got an address like "pecan-street-family-dentistry-texas--2"."""
    from marketing_ai import config, onboard
    base = onboard.slugify("Pecan Street Family Dentistry Texas Hill Country")
    assert base[35] == "-"
    (config.CLIENTS_DIR / base).mkdir(parents=True)
    second = onboard.unique_slug(base)
    assert "--" not in second and second == base[:35] + "-2"
    (config.CLIENTS_DIR / second).mkdir()
    assert onboard.unique_slug(base) == base[:35] + "-3"
    assert onboard.unique_slug("short-name") == "short-name"


def test_owner_home_only_promises_a_weekly_check_when_tracking_is_on(env):
    """The owner's home always said "We check again every Monday", even after weekly tracking was
    turned off on the admin page, so it promised a check that would never run."""
    from marketing_ai import tracking
    a = env["as"](env["alice"])
    store.add_geo_snapshot("alpha", {"score": 42, "answers": [], "groups": {}})
    page = a.get("/client/alpha").get_data(as_text=True)  # first visit turns weekly checks on
    assert "We check again every Monday" in page
    tracking.save(dashboard_mod.brands.load("alpha"), enabled=False)
    page = a.get("/client/alpha").get_data(as_text=True)
    assert "We check again every" not in page


def test_drafts_page_will_not_move_a_sent_email_back(env):
    """Reject or Back to pending on a sent email moved it back, where approving it again could send
    it to the whole list twice. The buttons are gone and a page loaded earlier is refused."""
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "content", "r-sent", [{"kind": "newsletter", "title": "Sent news", "body": "Hi"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Sent news"][0]["id"]
    store.update(did, status="approved")
    store.schedule(did, "2030-01-02T09:00")
    assert store.claim_for_send(did)
    store.finish_send(did, {"mode": "dry run"})
    page = a.get("/drafts?client=alpha&status=posted").get_data(as_text=True)
    assert "Sent news" in page and 'name="action" value="rejected"' not in page
    assert 'name="action" value="pending"' not in page
    for action in ("rejected", "pending", "approved"):
        msg = a.post(f"/draft/{did}", data={"action": action}, follow_redirects=True).get_data(as_text=True)
        assert "already went out" in msg and store.get(did)["status"] == "posted"
    # a posted social post can still go back to pending, since those are posted by hand
    store.add_drafts("alpha", "content", "r-li", [{"kind": "linkedin_post", "title": "Hand post", "body": "Hi"}])
    li = [d for d in store.list_drafts(client="alpha") if d["title"] == "Hand post"][0]["id"]
    store.mark_posted(li)
    a.post(f"/draft/{li}", data={"action": "pending"})
    assert store.get(li)["status"] == "pending"


def test_tracking_does_not_promise_a_check_without_buyer_questions(env):
    """With weekly tracking on and no buyer questions, the save message said "Next check Mon Jan 4 at
    9 AM, about $0.00 each time." and the card named a next check, but is_due never fires without
    questions, so that check would never run."""
    from marketing_ai.brand import save_profile
    b = dashboard_mod.brands.load("alpha")
    save_profile("alpha", {**b.data, "geo_queries": []})
    c = env["as"](env["boss"])
    page = c.post("/client/alpha/tracking", data={"enabled": "1", "weekday": "0", "hour": "9"},
                  follow_redirects=True).get_data(as_text=True)
    assert "no check runs until there are buyer questions" in page
    assert "Next check" not in page and "Next: <b>" not in page
    assert "No check runs until there are buyer questions." in page


def test_calendar_sent_list_keeps_owner_sends_when_others_sent_more_recently(env):
    # Before, /scheduled read the newest 50 sends of every client and then kept the owner's, so
    # 50 newer sends by others (the growth agent's outreach shares the table) hid alice's sends.
    ids = env["ids"]
    store.mark_posted(ids["alpha"])
    store.add_drafts("beta", "content", "r3", [{"kind": "linkedin_post", "title": f"beta {i}", "body": "b"} for i in range(60)])
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET status = 'posted', sent_at = '9999-01-01T00:00:00' WHERE client = 'beta'")
    assert [d["id"] for d in store.list_sent(15, ["alpha"])] == [ids["alpha"]]
    assert store.list_sent(15, []) == [] and len(store.list_sent(100, ["beta"])) == 61
    page = env["as"](env["alice"]).get("/scheduled").get_data(as_text=True)
    assert "ALPHA SECRET" in page and "BETA SECRET" not in page and "beta 1" not in page


def test_cancel_schedule_on_an_old_page_leaves_a_sent_email_alone(env):
    """Cancel schedule from a drafts page loaded before the send moved the sent email back to approved
    and wiped its send log, so scheduling it again sent it to the whole list twice."""
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "content", "r-unsched", [{"kind": "newsletter", "title": "Gone news", "body": "Hi"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Gone news"][0]["id"]
    store.update(did, status="approved")
    store.schedule(did, "2030-01-02T09:00")
    assert store.claim_for_send(did)
    msg = a.post(f"/draft/{did}", data={"action": "unschedule"}, follow_redirects=True).get_data(as_text=True)
    assert "going out right now" in msg and store.get(did)["status"] == "sending"
    store.finish_send(did, {"mode": "dry run", "sent": 3})
    msg = a.post(f"/draft/{did}", data={"action": "unschedule"}, follow_redirects=True).get_data(as_text=True)
    after = store.get(did)
    assert "already went out" in msg and after["status"] == "posted" and after["send_log"]
    # a scheduled email that hasn't gone out can still come off the schedule
    store.add_drafts("alpha", "content", "r-unsched2", [{"kind": "newsletter", "title": "Later news", "body": "Hi"}])
    later = [d for d in store.list_drafts(client="alpha") if d["title"] == "Later news"][0]["id"]
    store.update(later, status="approved")
    store.schedule(later, "2030-01-02T09:00")
    a.post(f"/draft/{later}", data={"action": "unschedule"})
    assert store.get(later)["status"] == "approved"


def test_admin_save_on_an_old_page_leaves_a_sent_email_alone(env):
    """Save on a drafts page loaded before the send rewrote the sent email's words, so the page showed
    words nobody got. Social posts and emails not yet out can still be edited."""
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "content", "r-asave", [{"kind": "newsletter", "title": "Out news", "body": "Old words"},
                                                    {"kind": "newsletter", "title": "Early news", "body": "Old words"},
                                                    {"kind": "instagram_post", "title": "A post", "body": "Old words"}])
    by = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    did = by["Out news"]
    store.update(did, status="approved")
    store.schedule(did, "2030-01-02T09:00")
    assert store.claim_for_send(did)
    msg = a.post(f"/draft/{did}", data={"action": "save", "title": "Out news", "body": "New words"},
                 follow_redirects=True).get_data(as_text=True)
    assert "going out right now" in msg
    assert store.get(did)["body"] == "Old words" and store.get(did)["status"] == "sending"
    store.finish_send(did, {"mode": "dry run", "sent": 3})
    for action in ("save", "posted"):  # edited words ride along with any button
        msg = a.post(f"/draft/{did}", data={"action": action, "title": "Out news", "body": "New words"},
                     follow_redirects=True).get_data(as_text=True)
        assert "already went out" in msg
        assert store.get(did)["body"] == "Old words" and store.get(did)["status"] == "posted"
    for t in ("Early news", "A post"):
        a.post(f"/draft/{by[t]}", data={"action": "save", "title": t, "body": "New words"})
        assert store.get(by[t])["body"] == "New words"


def test_images_on_an_old_page_leave_a_sent_email_alone(env):
    """Attach or Remove on a page loaded before the send changed a sent email's pictures, so the page
    showed images nobody got, and a removal mid-send dropped the picture from emails still going out.
    Emails not yet out and social posts can still change their pictures."""
    import io
    from marketing_ai import images
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 100
    a = env["as"](env["boss"])
    store.add_drafts("alpha", "content", "r-aimg", [{"kind": "newsletter", "title": "Out news", "body": "Words"},
                                                   {"kind": "newsletter", "title": "Early news", "body": "Words"},
                                                   {"kind": "instagram_post", "title": "A post", "body": "Words"}])
    by = {d["title"]: d["id"] for d in store.list_drafts(client="alpha")}
    did = by["Out news"]
    name = images.add(store.get(did), png)
    store.update(did, status="approved")
    store.schedule(did, "2030-01-02T09:00")
    assert store.claim_for_send(did)
    msg = a.post(f"/draft/{did}/images/{name}/delete", follow_redirects=True).get_data(as_text=True)
    assert "going out right now" in msg and images.names(store.get(did)) == [name]
    store.finish_send(did, {"mode": "dry run", "sent": 3})
    msg = a.post(f"/draft/{did}/images", data={"images": (io.BytesIO(png), "b.png")},
                 content_type="multipart/form-data", follow_redirects=True).get_data(as_text=True)
    assert "already went out" in msg and images.names(store.get(did)) == [name]
    msg = a.post(f"/draft/{did}/images/{name}/delete", follow_redirects=True).get_data(as_text=True)
    assert "already went out" in msg and images.names(store.get(did)) == [name]
    assert store.get(did)["status"] == "posted"
    for t in ("Early news", "A post"):
        a.post(f"/draft/{by[t]}/images", data={"images": (io.BytesIO(png), "b.png")}, content_type="multipart/form-data")
        (n,) = images.names(store.get(by[t]))
        a.post(f"/draft/{by[t]}/images/{n}/delete")
        assert images.names(store.get(by[t])) == []


def test_admin_home_shows_social_posts_that_are_due(env):
    """Home reused the name "mine" for each client's pending drafts, so after the loop it held drafts,
    not client names. The due check compared names against drafts and "Post N things now" never showed."""
    did = env["ids"]["alpha"]
    store.update(did, status="approved")
    store.schedule(did, "2020-01-01T09:00")
    page = env["as"](env["boss"]).get("/").get_data(as_text=True)
    assert "Post 1 thing now" in page


def test_admin_recent_lists_show_the_year_when_not_this_year(env, monkeypatch):
    """Admin Home "Recent runs" and Site check "Recent checks" cut the year off ("12-31 14:22"), so from
    Jan 1 last year's runs read as this year's. Now the year leads when it isn't this year."""
    f = dashboard_mod._stamp
    this_year = dashboard_mod.datetime.now().year
    assert f(f"{this_year}-01-01T00:05:09") == "01-01 00:05"
    assert f(f"{this_year - 1}-12-31T14:22:05") == f"{this_year - 1}-12-31 14:22"
    assert f("soon") == "soon" and f(None) == ""
    last = {"id": "x1", "pct": 55, "name": "Alpha Co", "url": "https://alpha.example", "issues": [],
            "created_at": f"{this_year - 1}-12-31T14:22:05"}
    monkeypatch.setattr(dashboard_mod.site_check, "recent", lambda *a, **k: [last])
    page = env["as"](env["boss"]).get("/check").get_data(as_text=True)
    assert f">{this_year - 1}-12-31 14:22<" in page and ">12-31 14:22<" not in page
    last["created_at"] = f"{this_year}-01-01T09:03:00"
    page = env["as"](env["boss"]).get("/check").get_data(as_text=True)
    assert ">01-01 09:03<" in page


def test_schedule_messages_name_the_year_when_it_is_not_this_year(env):
    """"Done. It goes to your list Friday, January 02 at 09:00 AM" and "Scheduled for Wed Jan 02 ..."
    left the year out, so a day picked in the wrong year read as if it were set right. The year now
    shows when it isn't this year, and stays out when it is."""
    from datetime import datetime, timedelta
    a = env["as"](env["alice"])
    store.add_drafts("alpha", "content", "r-year", [{"kind": "newsletter", "title": "Year news", "body": "Hi {first_name}"}])
    did = [d for d in store.list_drafts(client="alpha") if d["title"] == "Year news"][0]["id"]
    a.post("/client/alpha/email", data={"contacts": "pat@x.com, Pat", "reply_to": "alice@a.com", "mailing_address": "1 Main St"})
    page = a.post(f"/week/{did}", data={"action": "send", "later": "1", "when": "2030-01-04T14:05"},
                  follow_redirects=True).get_data(as_text=True)
    assert "It goes to your list Fri, Jan 4, 2030 at 2:05 PM." in page
    soon = (datetime.now() + timedelta(minutes=10)).replace(second=0, microsecond=0)
    page = a.post(f"/week/{did}", data={"action": "send", "later": "1", "when": soon.isoformat(timespec="minutes")},
                  follow_redirects=True).get_data(as_text=True)
    if soon.year == datetime.now().year:
        assert f"It goes to your list {soon:%a}, {soon:%b} {soon.day} at " in page and f", {soon.year} at" not in page
    # the admin drafts page says the same
    b = env["as"](env["boss"])
    store.add_drafts("alpha", "social", "r-year2", [{"kind": "linkedin_post", "title": "Year post", "body": "Hello"}])
    pid = [d for d in store.list_drafts(client="alpha") if d["title"] == "Year post"][0]["id"]
    store.update(pid, status="approved")
    page = b.post(f"/draft/{pid}", data={"action": "schedule", "when": "2031-03-10T10:30"},
                  follow_redirects=True).get_data(as_text=True)
    assert "Scheduled for Mon, Mar 10, 2031 at 10:30 AM." in page


def test_pages_for_a_business_that_does_not_exist_say_not_found(env):
    # Before, the admin's voice, doc, email, tracking and check now pages crashed with a server error
    # for a business link that no longer exists (or a typo), while the business home page said not found.
    app = env["app"].app
    app.config.update(TESTING=False, PROPAGATE_EXCEPTIONS=False)
    try:
        c = env["as"](env["boss"])
        for path in ("/client/nope", "/client/nope/voice", "/client/nope/doc/plan"):
            assert c.get(path).status_code == 404, path
        for path in ("/client/nope/email", "/client/nope/tracking", "/client/nope/check-now"):
            assert c.post(path, data={}).status_code == 404, path
        assert c.get("/client/alpha/voice").status_code == 200  # a real business still opens
    finally:
        app.config.update(TESTING=True, PROPAGATE_EXCEPTIONS=None)
