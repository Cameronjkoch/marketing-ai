"""The growth agent's door into Ravenmark: secret token, review queue, one-tap outreach sends."""
import json

import pytest

from marketing_ai import config, growth, mailer, store

TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def email(to="owner@joesac.com", **meta):
    return {"kind": "outreach_email", "title": "Quick question about Joe's AC",
            "body": "Hi {first_name}, I ran your site through our free check.", "meta": {"to": to, **meta}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETING_AI_MOCK", "1")
    monkeypatch.setenv("GROWTH_API_TOKEN", TOKEN)
    monkeypatch.setenv("EMAIL_DRY_RUN", "1")
    for k in ("GROWTH_AUTO_SEND", "OUTREACH_DAILY_CAP"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(config, "APP_PASSWORD", "")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "drafts.db")
    monkeypatch.setattr(config, "CLIENTS_DIR", tmp_path / "clients")
    monkeypatch.setattr(mailer, "OUTBOX", tmp_path / "outbox")
    folder = tmp_path / "clients" / "ravenmark"
    folder.mkdir(parents=True)
    (folder / "profile.yaml").write_text("name: Ravenmark\nwebsite: https://ravenmarkx.com\n", encoding="utf-8")
    (folder / "email_settings.json").write_text(json.dumps(
        {"from_name": "Ravenmark", "reply_to": "hello@ravenmarkx.com", "mailing_address": "1 Main St, Fort Worth, TX"}))
    from marketing_ai import dashboard
    dashboard.app.config["TESTING"] = True
    monkeypatch.setattr(dashboard, "open_locally", lambda: False)
    return dashboard.app.test_client()


def test_wrong_or_missing_token_looks_like_nothing_is_there(env):
    assert env.post("/api/growth/drafts", json={"drafts": [email()]}).status_code == 404
    assert env.get("/api/growth/status", headers={"Authorization": "Bearer nope"}).status_code == 404


def test_a_body_that_is_not_an_object_gets_a_plain_error(env):
    # A bare list of drafts (or a string or number) used to crash with a server error.
    for body in ([email()], "hi", 5):
        r = env.post("/api/growth/drafts", headers=AUTH, json=body)
        assert r.status_code == 400
        assert "drafts" in r.get_json()["error"]
    assert env.get("/api/growth/status", headers=AUTH).get_json()["drafts_by_status"] == {}


def test_short_server_token_is_refused(env, monkeypatch):
    monkeypatch.setenv("GROWTH_API_TOKEN", "short")
    assert env.get("/api/growth/status", headers={"Authorization": "Bearer short"}).status_code == 404


def test_drafts_land_pending_in_ravenmark_queue(env):
    post = {"kind": "linkedin_post", "title": "Why AI answers skip local shops", "body": "Post text"}
    r = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(), post, {"kind": "tweet", "title": "x", "body": "y"}]})
    out = r.get_json()
    assert r.status_code == 200 and out["added"] == 2 and out["auto_scheduled"] == 0
    assert out["skipped"][0]["reason"].startswith("kind must be")
    rows = store.list_drafts(client="ravenmark")
    assert {d["status"] for d in rows} == {"pending"} and {d["agent"] for d in rows} == {"growth"}


def test_never_emails_the_same_person_twice(env):
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]})
    out = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(to="OWNER@joesac.com")]}).get_json()
    assert out["added"] == 0 and out["skipped"][0]["reason"] == "already contacted"


def test_same_person_twice_in_one_call_is_emailed_once(env):
    out = env.post("/api/growth/drafts", headers=AUTH,
                   json={"drafts": [email(), email(to="Owner@JoesAC.com"), email(to="hi@other.com")]}).get_json()
    assert out["added"] == 2 and [s["reason"] for s in out["skipped"]] == ["already contacted"]
    to = sorted(d["meta"]["to"] for d in store.list_drafts(client="ravenmark"))
    assert to == ["hi@other.com", "owner@joesac.com"]


def test_outreach_needs_a_real_address(env):
    out = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(to="not-an-email")]}).get_json()
    assert out["added"] == 0


@pytest.mark.parametrize("field,value", [("body", None), ("title", None), ("body", ["Hi"]), ("title", {"x": 1})])
def test_null_or_non_text_title_or_body_is_skipped(env, monkeypatch, field, value):
    # str(None) is "None", so a JSON null used to become an email whose whole text was "None",
    # and with auto send on it went straight to a real business.
    monkeypatch.setenv("GROWTH_AUTO_SEND", "1")
    out = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [{**email(), field: value}]}).get_json()
    assert out["added"] == 0 and out["auto_scheduled"] == 0
    assert out["skipped"][0]["reason"].startswith("title and body")
    assert store.list_drafts(client="ravenmark") == []


def test_approving_outreach_schedules_it_and_sends_to_one_person(env, monkeypatch):
    from marketing_ai import dashboard
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(first_name="Joe")]}).get_json()["ids"]
    with env.session_transaction() as s:
        s["ok"] = True  # admin
    d = store.get(did)
    env.post(f"/draft/{did}", data={"action": "approved", "title": d["title"], "body": d["body"]})
    d = store.get(did)
    assert d["status"] == "scheduled"
    monkeypatch.setattr(dashboard, "_is_due", lambda d, now=None: True)
    assert dashboard.send_due_now() == 1
    d = store.get(did)
    assert d["status"] == "posted" and d["send_log"]["recipients"] == 1
    (eml,) = list(mailer.OUTBOX.glob("*.eml"))
    text = eml.read_text()
    assert "owner@joesac.com" in text and "Hi Joe" in text and "Not interested? Just reply" in text and "Unsubscribe: http" not in text
    assert "List-Unsubscribe:" in text  # the hidden inbox unsubscribe button still works


def test_unsubscribed_person_is_blocked(env):
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]}).get_json()["ids"]
    from marketing_ai import brand
    mailer.unsubscribe(brand.load("ravenmark"), "owner@joesac.com")
    assert growth.schedule_outreach(store.get(did)) is False


def test_outreach_to_someone_already_unsubscribed_is_skipped_up_front(env, monkeypatch):
    # e.g. they opted out of Ravenmark's newsletter. The draft could never send, so it shouldn't sit in the queue.
    monkeypatch.setenv("GROWTH_AUTO_SEND", "1")
    from marketing_ai import brand
    mailer.unsubscribe(brand.load("ravenmark"), "owner@joesac.com")
    out = env.post("/api/growth/drafts", headers=AUTH,
                   json={"drafts": [email(to="Owner@JoesAC.com"), email(to="owner@other.com")]}).get_json()
    assert out["added"] == 1 and out["auto_scheduled"] == 1
    assert [s["reason"] for s in out["skipped"]] == ["unsubscribed"]
    assert [d["meta"]["to"] for d in store.list_drafts(client="ravenmark")] == ["owner@other.com"]


def test_auto_send_respects_daily_cap(env, monkeypatch):
    monkeypatch.setenv("GROWTH_AUTO_SEND", "1")
    monkeypatch.setenv("OUTREACH_DAILY_CAP", "2")
    drafts = [email(to=f"owner{i}@shop{i}.com") for i in range(4)]
    out = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": drafts}).get_json()
    assert out["added"] == 4 and out["auto_scheduled"] == 2
    statuses = sorted(d["status"] for d in store.list_drafts(client="ravenmark"))
    assert statuses == ["pending", "pending", "scheduled", "scheduled"]


def test_status_has_counts_but_no_customer_emails(env):
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]})
    s = env.get("/api/growth/status", headers=AUTH).get_json()
    assert s["drafts_by_status"] == {"pending": 1} and s["email_blockers"] == []
    assert "signups_total" in s["funnel"] and s["auto_send"] is False
    assert "owner@joesac.com" not in json.dumps(s["funnel"])


@pytest.mark.parametrize("pasted", ["  " + TOKEN + "  ", "GROWTH_API_TOKEN=" + TOKEN, '"' + TOKEN + '"'])
def test_token_survives_sloppy_pasting(env, monkeypatch, pasted):
    monkeypatch.setenv("GROWTH_API_TOKEN", pasted)
    assert env.get("/api/growth/status", headers=AUTH).status_code == 200


def test_draft_card_shows_image_idea_and_sources(env):
    post = {"kind": "instagram_post", "title": "Page title tip", "body": "Post text",
            "meta": {"image_idea": "A phone showing a Google result",
                     "sources": ["https://example.com/study", "javascript:alert(1)"]}}
    one = {"kind": "linkedin_post", "title": "One source", "body": "Text", "meta": {"sources": "https://example.org/a"}}
    assert env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [post, one]}).get_json()["added"] == 2
    with env.session_transaction() as s:
        s["ok"] = True  # signed in as admin, the only one who sees Ravenmark's own queue
    page = env.get("/drafts?client=ravenmark").get_data(as_text=True)
    assert "A phone showing a Google result" in page and "Sources" in page
    assert '<a href="https://example.com/study"' in page and '<a href="https://example.org/a"' in page
    assert 'href="javascript:' not in page and "javascript:alert(1)" in page  # shown as text, never a link


def test_outreach_bcc_copies_the_sender(env, monkeypatch):
    from marketing_ai import brand
    monkeypatch.setenv("OUTREACH_BCC", "me@outlook.com")
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]}).get_json()["ids"]
    mailer.send_draft(store.get(did), brand.load("ravenmark"))
    (eml,) = list(mailer.OUTBOX.glob("*.eml"))
    assert "Bcc: me@outlook.com" in eml.read_text()


def test_resend_payload_carries_bcc(env, monkeypatch):
    import io
    import urllib.request
    from marketing_ai import brand
    sent = {}

    def fake_urlopen(req, timeout=None, context=None):
        sent.update(json.loads(req.data))
        return io.BytesIO(b"{}")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]}).get_json()["ids"]
    m = mailer.build(store.get(did), brand.load("ravenmark"), "owner@joesac.com")
    m["Bcc"] = "me@outlook.com"
    mailer._resend_api(m, "key", None)
    assert sent["bcc"] == ["me@outlook.com"] and sent["to"] == ["owner@joesac.com"]


@pytest.mark.parametrize("given,want", [("  Joe ", "Joe"), ("   ", None), (5, None), (None, None), (["Joe"], None)])
def test_outreach_first_name_is_tidy_text_or_left_out(env, given, want):
    # a blank first name read "Hi   ," and a number crashed the send with a TypeError
    r = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(first_name=given)]})
    assert r.get_json()["added"] == 1
    d = store.list_drafts(client="ravenmark")[0]
    assert d["meta"].get("first_name") == want
    from marketing_ai import brand as brands
    b = brands.load("ravenmark")
    people = mailer.recipients(d, b)
    body = mailer.build(d, b, people[0]["email"], people[0]["first_name"]).get_body().get_content()
    assert body.startswith(f"Hi {want or 'there'}, I ran")


@pytest.mark.parametrize("title,name,want", [
    ("Quick question, {first_name}", "Joe", "Quick question, Joe"),
    ("Quick question, {first_name}?", "", "Quick question?"),
    ("{first_name}, your spring checklist", "", "Your spring checklist"),
    ("Follow-up 2: {first_name}, one more idea", "Ann", "Ann, one more idea"),
    ("No name here", "", "No name here"),
])
def test_subject_fills_first_name_like_the_body(env, title, name, want):
    # the body filled {first_name} but the subject sent it as the literal text "{first_name}"
    from marketing_ai import brand as brands
    d = {**email(), "title": title}
    m = mailer.build(d, brands.load("ravenmark"), "owner@joesac.com", name)
    assert m["Subject"] == want and "{" not in m["Subject"]


@pytest.mark.parametrize("title,body,name,subject,start", [
    ("A quick idea for {first_name}'s shop", "{first_name}'s site looks great. I liked {first_name}\u2019s menu.", "",
     "A quick idea for your shop", "Your site looks great. I liked your menu."),
    ("{first_name}'s free AI check", "Hi {first_name}, {first_name}'s page", "", "Your free AI check", "Hi there, your page"),
    ("A quick idea for {first_name}'s shop", "{first_name}'s site looks great.", "Ann",
     "A quick idea for Ann's shop", "Ann's site looks great."),
])
def test_first_name_possessive_reads_your_when_there_is_no_name(env, title, body, name, subject, start):
    # with no first name, "{first_name}'s shop" became "there's shop" in the body and "for's shop" in the subject
    from marketing_ai import brand as brands
    m = mailer.build({**email(), "title": title, "body": body}, brands.load("ravenmark"), "owner@joesac.com", name)
    assert m["Subject"] == subject
    assert m.get_body().get_content().startswith(start)


@pytest.mark.parametrize("name,want", [
    ("jane", "Jane"), ("JANE", "Jane"), ("mary-jane", "Mary-Jane"), ("JO-ANN", "Jo-Ann"), ("o'brien", "O'Brien"),
    ("jos\u00e9", "Jos\u00e9"), ("DeShawn", "DeShawn"), ("mcKay", "mcKay"), ("AJ", "AJ"), ("TJ SMITH", "TJ Smith"),
    ("  jane  ", "Jane"),
])
def test_first_name_typed_all_lowercase_or_all_caps_reads_like_a_name(env, name, want):
    # lists from sign-up forms hold "jane" or "JANE", so emails opened "Hi jane," or "Hi JANE,"
    from marketing_ai import brand as brands
    d = {**email(), "title": "A quick idea, {first_name}", "body": "Hi {first_name}, hello."}
    m = mailer.build(d, brands.load("ravenmark"), "owner@joesac.com", name)
    assert m["Subject"] == f"A quick idea, {want}"
    assert m.get_body().get_content().startswith(f"Hi {want}, hello.")


def test_status_shows_why_a_send_failed_without_the_address(env):
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(), email(to="owner@other.com")]})
    failed, fine = sorted(d["id"] for d in store.list_drafts(client="ravenmark"))
    store.unschedule(failed, "approved", {"error": "550 5.1.1 <owner@joesac.com>: Recipient address rejected",
                                          "at": "2026-12-13T10:49:00"})
    s = env.get("/api/growth/status", headers=AUTH).get_json()
    rows = {d["id"]: d for d in s["recent_drafts"]}
    assert rows[failed]["send_error"] == "550 5.1.1 <[address]>: Recipient address rejected"
    assert "send_error" not in rows[fine] and "send_log" not in rows[fine]
    assert "owner@joesac.com" not in json.dumps(s)


def test_status_lists_old_failed_sends_past_the_recent_60(env):
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]})
    failed = store.list_drafts(client="ravenmark")[0]["id"]
    store.unschedule(failed, "approved", {"error": "550 <owner@joesac.com> rejected", "at": "2026-12-13T10:49:00"})
    store.add_drafts("ravenmark", "growth", "later", [{"kind": "note", "title": f"n{i}", "body": "b"} for i in range(60)])
    s = env.get("/api/growth/status", headers=AUTH).get_json()
    assert failed not in {d["id"] for d in s["recent_drafts"]}
    assert [f["id"] for f in s["failed_sends"]] == [failed]
    assert s["failed_sends"][0]["send_error"] == "550 <[address]> rejected" and s["failed_sends"][0]["since"]
    assert "owner@joesac.com" not in json.dumps(s)


def test_status_reports_a_sent_email_the_mail_service_refused(env, monkeypatch):
    """A refused recipient comes back in send_log["failed"] and the draft is still marked sent
    (posted). Before, the status showed it with no error, so the agent logged it as delivered."""
    from marketing_ai import dashboard
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(), email(to="owner@other.com")]})
    refused, fine = sorted(d["id"] for d in store.list_drafts(client="ravenmark"))
    for did in (refused, fine):
        store.update(did, status="approved")
        store.schedule(did, "2026-01-01T00:00")
    real = mailer._deliver

    def deliver(msgs, force_real=False):
        if msgs[0]["To"] == "owner@joesac.com":
            return {"mode": "resend api", "sent": 0, "at": "2026-12-30T10:00:00",
                    "failed": ["owner@joesac.com: Resend said 422: {\"message\": \"Invalid `to` field\"}"]}
        return real(msgs, force_real)
    monkeypatch.setattr(mailer, "_deliver", deliver)
    assert dashboard.send_due_now() == 2
    assert store.get(refused)["status"] == "posted"  # unchanged: it is not retried on its own
    s = env.get("/api/growth/status", headers=AUTH).get_json()
    rows = {d["id"]: d for d in s["recent_drafts"]}
    assert rows[refused]["send_error"].startswith("1 of 1 didn't go through. [address]: Resend said 422")
    assert "send_error" not in rows[fine]
    assert [f["id"] for f in s["failed_sends"]] == [refused] and s["failed_sends"][0]["since"]
    assert "owner@joesac.com" not in json.dumps(s)


def test_status_failed_sends_empty_when_nothing_failed(env):
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]})
    assert env.get("/api/growth/status", headers=AUTH).get_json()["failed_sends"] == []


@pytest.mark.parametrize("title,name", [("Quick question\nabout your site", ""), ("Quick question\r\nabout your site", ""),
                                        ("Quick question {first_name}\nabout your site", "Joe\n")])
def test_subject_with_a_line_break_still_sends(env, title, name):
    # EmailMessage refuses a Subject with a line break, so before, such a draft failed to send every time
    from marketing_ai import brand as brands
    m = mailer.build({**email(), "title": title}, brands.load("ravenmark"), "owner@joesac.com", name)
    assert "\n" not in m["Subject"] and "\r" not in m["Subject"]
    assert m["Subject"].startswith("Quick question") and m["Subject"].endswith("about your site")
    assert b"about your site" in bytes(m)


@pytest.mark.parametrize("kind", ["newsletter", "instagram_post", "note"])
def test_only_outreach_is_one_tap_send_whatever_meta_says(env, kind):
    # auto_schedule and images are set by the app, never by the caller. Before, a newsletter sent in
    # with meta.auto_schedule true was approved straight onto the schedule for a minute later, so it
    # went to the whole customer list without the owner picking a time.
    draft = {"kind": kind, "title": "Tips for December", "body": "Three things to check on your site.",
             "meta": {"auto_schedule": True, "images": ["a1b2c3d4.png"], "image_idea": "a calendar"}}
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [draft]}).get_json()["ids"]
    d = store.get(did)
    assert "auto_schedule" not in d["meta"] and "images" not in d["meta"]
    assert d["meta"]["image_idea"] == "a calendar"
    with env.session_transaction() as s:
        s["ok"] = True  # admin
    env.post(f"/draft/{did}", data={"action": "approved", "title": d["title"], "body": d["body"]})
    d = store.get(did)
    assert d["status"] == "approved" and not d.get("scheduled_for")


def test_outreach_still_one_tap_and_caller_images_dropped(env):
    (did,) = env.post("/api/growth/drafts", headers=AUTH,
                      json={"drafts": [email(auto_schedule=False, images=["a1b2c3d4.png"])]}).get_json()["ids"]
    meta = store.get(did)["meta"]
    assert meta["auto_schedule"] is True and "images" not in meta


def test_outreach_address_copied_from_a_mailto_link(env):
    """"mailto:owner@joesac.com" passed as an address, so it was queued with mailto: in front, the
    send failed, and it slipped past the already contacted and unsubscribed checks."""
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]})
    out = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [
        email(to="mailto:Owner@JoesAC.com"), email(to="mailto:hi@other.com?subject=Hello"),
        email(to="mailto:")]}).get_json()
    assert out["added"] == 1
    assert [s["reason"] for s in out["skipped"]][0] == "already contacted"
    assert sorted(d["meta"]["to"] for d in store.list_drafts(client="ravenmark")) == ["hi@other.com", "owner@joesac.com"]


def test_old_uncleaned_address_still_counts_as_contacted(env):
    """Drafts saved before addresses were cleaned (12-17) hold "mailto:Owner@JoesAC.com" or mixed case.
    The check compared them as saved, so owner@joesac.com could be emailed a second time."""
    store.add_drafts("ravenmark", "growth", "old", [
        {**email(), "meta": {"to": "mailto:Owner@JoesAC.com"}}, {**email(), "meta": {"to": " Hi@Other.com "}}])
    out = env.post("/api/growth/drafts", headers=AUTH,
                   json={"drafts": [email(), email(to="hi@other.com"), email(to="new@third.com")]}).get_json()
    assert out["added"] == 1 and [s["reason"] for s in out["skipped"]] == ["already contacted"] * 2
    assert growth.already_contacted("OWNER@joesac.com")


def test_admin_test_email_says_failed_when_resend_fails(env, monkeypatch):
    """Resend failures come back in the send log instead of raising, so the admin queue said
    "Test sent to ..." for a test that never left."""
    from marketing_ai import dashboard
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]}).get_json()["ids"]
    with env.session_transaction() as s:
        s["ok"] = True  # admin
    d = store.get(did)

    def send(log):
        monkeypatch.setattr(dashboard.mailer, "send_test", lambda *a, **k: log)
        return env.post(f"/draft/{did}", data={"action": "test", "test_to": "me@example.com",
                                                "title": d["title"], "body": d["body"]},
                        follow_redirects=True).get_data(as_text=True)

    page = send({"mode": "resend api", "sent": 0, "failed": ["me@example.com: Resend said 403: domain not verified"]})
    assert "Test failed: me@example.com: Resend said 403" in page and "Test sent to" not in page
    page = send({"mode": "resend api", "sent": 1, "failed": []})
    assert "Test sent to me@example.com." in page and "Test failed" not in page


def test_sent_outreach_card_says_one_contact_not_contacts(env, monkeypatch):
    """Every one-to-one outreach email goes to one person, so the admin queue said "Sent to 1 of 1 contacts"."""
    from marketing_ai import dashboard
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email()]}).get_json()["ids"]
    with env.session_transaction() as s:
        s["ok"] = True  # admin
    d = store.get(did)
    env.post(f"/draft/{did}", data={"action": "approved", "title": d["title"], "body": d["body"]})
    monkeypatch.setattr(dashboard, "_is_due", lambda d, now=None: True)
    assert dashboard.send_due_now() == 1
    page = env.get("/drafts?client=ravenmark&status=posted").get_data(as_text=True)
    assert "to 1 of 1 contact</b>" in page and "1 of 1 contacts" not in page



def test_a_sent_outreach_email_rejected_later_still_counts_as_contacted(env):
    """A sent email rejected afterwards (before the drafts page stopped that) no longer counted, so
    the agent could email the same person again. An unsent rejected one can still be rewritten."""
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(), email(to="hi@other.com")]})
    sent, unsent = sorted(store.list_drafts(client="ravenmark"), key=lambda d: d["id"])
    store.update(sent["id"], status="approved")
    store.schedule(sent["id"], "2030-01-01T09:00")
    assert store.claim_for_send(sent["id"])
    store.finish_send(sent["id"], {"mode": "dry run"})
    store.update(sent["id"], status="rejected")
    store.update(unsent["id"], status="rejected")
    out = env.post("/api/growth/drafts", headers=AUTH,
                   json={"drafts": [email(), email(to="hi@other.com")]}).get_json()
    assert out["added"] == 1 and [s["reason"] for s in out["skipped"]] == ["already contacted"]


def test_editing_yesterdays_sent_email_does_not_use_todays_cap(env):
    from datetime import datetime, timedelta
    env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [email(), email("b@x.com"), email("c@x.com")]})
    ids = [d["id"] for d in store.list_drafts(client="ravenmark")]
    yesterday = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    with store.connect() as conn:
        conn.execute("UPDATE drafts SET status = 'posted', sent_at = ?, updated_at = ? WHERE id = ?", (yesterday, yesterday, ids[0]))
        conn.execute("UPDATE drafts SET status = 'posted', sent_at = ?, updated_at = ? WHERE id = ?", (yesterday, yesterday, ids[1]))
    assert growth.sent_today() == 0
    store.update(ids[0], body="Fixed a typo after it went out.")  # Save edits on the drafts page
    assert growth.sent_today() == 0
    store.update(ids[2], status="approved")
    store.schedule(ids[2], datetime.now().isoformat(timespec="minutes"))
    assert growth.sent_today() == 1  # queued today
    store.finish_send(ids[2], {})
    assert growth.sent_today() == 1  # sent today


def test_fact_check_results_are_set_by_the_app_not_the_caller(env):
    # Growth drafts are never fact checked, yet meta.claims_checked sent in showed "Fact check passed"
    # on the admin drafts page, and claims that weren't text crashed that page with a server error.
    draft = {"kind": "linkedin_post", "title": "Building in public", "body": "What we fixed this week.",
             "meta": {"claims_checked": True, "claims": [5], "warnings": "too long", "image_idea": "a desk"}}
    (did,) = env.post("/api/growth/drafts", headers=AUTH, json={"drafts": [draft]}).get_json()["ids"]
    meta = store.get(did)["meta"]
    assert not {"claims", "claims_checked", "warnings"} & set(meta)
    assert meta["image_idea"] == "a desk"
    with env.session_transaction() as s:
        s["ok"] = True  # admin
    r = env.get("/drafts?status=pending")
    assert r.status_code == 200
    assert b"Building in public" in r.data and b"Fact check passed" not in r.data
