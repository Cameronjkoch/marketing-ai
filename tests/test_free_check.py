"""The free public "Does AI recommend you?" check: email gate, caps, report.

    python -m pytest tests -q
"""
import csv
import io
import socket

import pytest

from marketing_ai import config, free_check, geo, site_audit
from marketing_ai.brand import Brand
from urllib.parse import urlparse

AUDIT = {"url": "https://joesac.com/", "https": True, "title_length": 30, "meta_description_length": 0,
         "h1": ["Joe's AC"], "word_count": 120, "internal_links": 2, "images": 0, "images_missing_alt": 0,
         "schema_types": [], "sitemap_found": False, "llms_txt_found": False, "robots_txt_found": True,
         "ai_crawlers_blocked": [], "h2": [], "visible_text_sample": "hi"}
FORM = {"url": "joesac.com", "business_name": "Joe's AC", "city": "Fort Worth", "business_type": "AC repair company"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETING_AI_MOCK", "1")
    monkeypatch.setenv("ADMIN_EMAILS", "boss@ravenmarkx.com")
    for k in ("FREE_CHECK_DAILY_CAP", "FREE_CHECK_PER_IP", "FREE_CHECK_PER_EMAIL", "FREE_CHECK_AUDIT_CAP"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(config, "APP_PASSWORD", "")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "drafts.db")
    from marketing_ai import dashboard
    dashboard.app.config["TESTING"] = True
    dashboard._free_ips.clear()

    audited = []
    monkeypatch.setattr(site_audit, "audit", lambda url: audited.append(url) or dict(AUDIT))
    asked = []

    def fake_ask(brand):
        asked.append(brand.get("geo_queries"))
        return [{"platform": geo.CORE_PLATFORM, "query": q, "answer": "", "sources": [],
                 "mentioned": i == 0, "businesses": ["Cool Breeze HVAC"]} for i, q in enumerate(brand.get("geo_queries"))]
    monkeypatch.setattr(geo, "ask_assistants", fake_ask)
    monkeypatch.setattr(free_check, "spawn", free_check.run_ai)  # run inline instead of in a thread
    return {"c": dashboard.app.test_client(), "asked": asked, "audited": audited}


def start(c, ip="1.1.1.1", **over):
    r = c.post("/free-check", data={**FORM, **over}, environ_base={"REMOTE_ADDR": ip})
    assert r.status_code == 302, r.get_data(as_text=True)[:400]
    return r.headers["Location"]


def test_form_is_public(env):
    r = env["c"].get("/free-check")
    assert r.status_code == 200 and "Does AI recommend your business?" in r.get_data(as_text=True)


def test_questions_use_city_and_type():
    qs = free_check.questions("Fort Worth", "AC Repair Company")
    assert len(qs) == 3 and all("AC repair company" in q and "Fort Worth" in q for q in qs)
    assert "AI club" in free_check.questions("Fort Worth", "AI Club")[0]


def test_questions_keep_brand_spellings_in_the_business_type():
    assert free_check.questions("Denver", "iPhone Repair Shop")[0] == "What's the best iPhone repair shop in Denver?"
    assert free_check.questions("", "QuickBooks Bookkeeper")[0] == "What's the best QuickBooks bookkeeper?"
    assert "CrossFit gym" in free_check.questions("Austin", "CrossFit Gym")[1]
    assert "eBay consignment store" in free_check.questions("Tulsa", "eBay Consignment Store")[2]
    assert "a good dentist" in free_check.questions("Denver", "Dentist")[1]  # plain words still lowercased


def test_questions_drop_sentence_words_before_the_business_type():
    # "What you do" is often answered as a sentence. Before, this read "What's the best a plumber in Denver?"
    for typed in ("A plumber", "a plumber.", "We are a plumber", "We're a plumber", "I'm a plumber!",
                  "I\u2019m a plumber", "The plumber", "  an   plumber "):
        assert free_check.questions("Denver", typed)[0] == "What's the best plumber in Denver?", typed
    assert free_check.questions("", "An HVAC company")[0] == "What's the best HVAC company?"
    assert free_check.questions("Austin", "We run a CrossFit gym.")[1] == "Can you recommend a good CrossFit gym near Austin?"
    # Words that only look like an article are kept
    assert free_check.questions("Denver", "A/C repair")[0] == "What's the best A/C repair service in Denver?"
    assert free_check.questions("Denver", "Theater")[0] == "What's the best theater in Denver?"
    assert free_check.questions("Denver", "Bakery")[0] == "What's the best bakery in Denver?"
    assert free_check.questions("Denver", "A")[0] == "What's the best a in Denver?"  # nothing left, keep as typed


def test_questions_drop_we_are_without_an_article():
    # Before, "We are plumbers" kept the sentence words: "What's the best we are plumbers in Denver?"
    assert free_check.questions("Denver", "We are plumbers")[0] == "What are the best plumbers in Denver?"
    assert free_check.questions("Denver", "I'm photographer")[0] == "What's the best photographer in Denver?"
    assert free_check.questions("", "We run catering.")[0] == "What's the best catering service?"
    assert free_check.questions("Austin", "we own the bakery")[0] == "What's the best bakery in Austin?"
    assert free_check.questions("Denver", "We are")[0] == "What's the best we are in Denver?"  # nothing left, keep as typed
    assert free_check.questions("Denver", "Weavers")[0] == "What are the best weavers in Denver?"  # not "we"


def test_questions_drop_our_my_and_we_sell_before_the_business_type():
    # Before, "Our bakery" asked AI "Can you recommend a good our bakery near Reno?" and "We sell candles"
    # asked "What are the best we sell candles in Reno?".
    assert free_check.questions("Reno", "Our bakery")[1] == "Can you recommend a good bakery near Reno?"
    assert free_check.questions("Reno", "my dental practice.")[0] == "What's the best dental practice in Reno?"
    assert free_check.questions("Reno", "We run our family bakery")[0] == "What's the best family bakery in Reno?"
    assert free_check.questions("Reno", "We sell candles")[0] == "What are the best candles in Reno?"
    assert free_check.questions("", "We do roofing")[0] == "What's the best roofing service?"
    assert free_check.questions("Reno", "I provide tutoring")[1] == "Can you recommend a good tutoring service near Reno?"
    # Words that only start like them are kept
    assert free_check.questions("Reno", "Mystery shopping")[0] == "What's the best mystery shopping in Reno?"
    assert free_check.questions("Reno", "Doors and windows")[0] == "What are the best doors and windows in Reno?"
    assert free_check.questions("Reno", "Our")[0] == "What's the best our in Reno?"  # nothing left, keep as typed


def test_questions_read_attorneys_at_law_as_a_job_title():
    # Before, "Attorneys at law" asked AI "What's the best attorneys at law firm in Reno?", since "law" got
    # "firm" and the plural "attorneys" was missed. A title "at law" is read by the word before it.
    assert free_check.questions("Reno", "Attorneys at law")[0] == "What are the best attorneys at law in Reno?"
    assert free_check.questions("Reno", "Attorney at law")[1] == "Can you recommend a good attorney at law near Reno?"
    assert free_check.questions("", "attorneys-at-law")[2] == "Which attorneys-at-law have the best reviews?"
    assert free_check.questions("Reno", "Counselor at law")[0] == "What's the best counselor at law in Reno?"
    # The field "law" still gets "firm"
    assert free_check.questions("Reno", "Family law")[0] == "What's the best family law firm in Reno?"
    assert free_check.questions("Reno", "Law")[0] == "What's the best law firm in Reno?"


def test_questions_read_right_for_a_field_typed_without_ing():
    # Before, "Real estate" asked AI "Can you recommend a good real estate near Denver?" and "Pest control"
    # "What's the best pest control in Denver?". The field gets the noun a customer would ask for.
    assert free_check.questions("Denver", "Real estate")[1] == "Can you recommend a good real estate agent near Denver?"
    assert free_check.questions("Denver", "Pest Control")[0] == "What's the best pest control service in Denver?"
    assert free_check.questions("Denver", "Lawn care")[2] == "Which lawn care service in Denver has the best reviews?"
    assert free_check.questions("Denver", "Family law")[0] == "What's the best family law firm in Denver?"
    assert free_check.questions("Denver", "We do auto repair.")[0] == "What's the best auto repair service in Denver?"
    assert free_check.questions("Denver", "Lawn care in Denver")[0] == "What's the best lawn care service in Denver?"
    assert free_check.questions("", "Web design")[0] == "What's the best web design service?"
    # A noun already there, a phrase with "of", and an online skin care brand (sells products) stay as typed
    assert free_check.questions("Denver", "Auto repair shop")[0] == "What's the best auto repair shop in Denver?"
    assert free_check.questions("Denver", "Insurance agency")[0] == "What's the best insurance agency in Denver?"
    assert free_check.questions("Denver", "AC Repair Company")[0] == "What's the best AC repair company in Denver?"
    assert free_check.questions("Denver", "Department of insurance")[0] == "What's the best department of insurance in Denver?"
    assert free_check.questions("", "Skin care")[0] == "What's the best skin care?"


def test_questions_read_right_for_hvac_typed_alone():
    # Before, "HVAC" asked AI "Can you recommend a good HVAC near Waco?".
    assert free_check.questions("Waco", "HVAC")[1] == "Can you recommend a good HVAC company near Waco?"
    assert free_check.questions("", "HVAC")[0] == "What's the best HVAC company?"
    assert free_check.questions("Waco", "Plumbing and HVAC")[0] == "What's the best plumbing and HVAC company in Waco?"
    assert free_check.questions("Waco", "HVAC contractors")[0] == "What are the best HVAC contractors in Waco?"
    assert free_check.questions("Waco", "HVAC company")[0] == "What's the best HVAC company in Waco?"


def test_questions_read_right_for_a_medical_field_or_dance_typed_alone():
    # Before, "Orthodontics" asked AI "Can you recommend a good orthodontics near Denver?".
    assert free_check.questions("Denver", "Orthodontics")[1] == "Can you recommend a good orthodontics practice near Denver?"
    assert free_check.questions("Denver", "Pediatrics")[0] == "What's the best pediatrics practice in Denver?"
    assert free_check.questions("Reno", "Dermatology")[2] == "Which dermatology practice in Reno has the best reviews?"
    assert free_check.questions("Reno", "Dance")[1] == "Can you recommend a good dance studio near Reno?"
    assert free_check.questions("", "Logistics")[0] == "What's the best logistics company?"
    assert free_check.questions("Reno", "Orthodontics office")[0] == "What's the best orthodontics office in Reno?"
    assert free_check.questions("Reno", "Dance studios")[0] == "What are the best dance studios in Reno?"


def test_questions_read_right_for_a_plural_business_type():
    # Before, "Plumbers" asked "Can you recommend a good plumbers near Denver?" and "Which plumbers ... has"
    assert free_check.questions("Denver", "Plumbers") == [
        "What are the best plumbers in Denver?", "Can you recommend good plumbers near Denver?",
        "Which plumbers in Denver have the best reviews?"]
    assert free_check.questions("", "Coffee roasters.") == [
        "What are the best coffee roasters?", "Can you recommend good coffee roasters?",
        "Which coffee roasters have the best reviews?"]
    assert free_check.questions("Austin", "We are dentists")[1] == "Can you recommend good dentists near Austin?"
    assert free_check.questions("Denver", "HVAC services")[2] == "Which HVAC services in Denver have the best reviews?"
    assert free_check.questions("Denver", "Roofers in Denver")[0] == "What are the best roofers in Denver?"
    # Words ending in s that aren't plurals keep the singular wording
    for typed in ("Glass shop", "Stained glass", "Fitness", "Tennis", "Logistics", "Party bus", "Local news",
                  "Gas", "Joe's", "Moving and storage"):
        assert free_check.questions("Denver", typed)[0].startswith("What's the best "), typed
    assert free_check.questions("Denver", "Dentist")[1] == "Can you recommend a good dentist near Denver?"
    assert free_check.questions("Austin", "Plumber in Dallas")[0].startswith("What's the best plumber")  # a town, not the trade
    assert free_check.questions("Denver", "Bank of Texas")[0].startswith("What's the best bank")
    assert free_check.questions("Austin", "Movers near the lakes")[0].startswith("What are the best movers")


def test_questions_read_right_for_mechanics_and_pilates():
    # Before, "Auto mechanics" asked "What's the best auto mechanics in Denver?" (the "ics" rule read it
    # as a field like logistics), and "Pilates" asked "What are the best pilates in Denver?".
    assert free_check.questions("Denver", "Auto mechanics") == [
        "What are the best auto mechanics in Denver?", "Can you recommend good auto mechanics near Denver?",
        "Which auto mechanics in Denver have the best reviews?"]
    assert free_check.questions("", "Diesel mechanics")[0] == "What are the best diesel mechanics?"
    # Still singular ("has the best reviews"). Since 12-29 it also gets "studio".
    assert free_check.questions("Denver", "Pilates") == [
        "What's the best pilates studio in Denver?", "Can you recommend a good pilates studio near Denver?",
        "Which pilates studio in Denver has the best reviews?"]
    # Still read as one field, not a plural ("are the best"). Since 12-28 it also gets "practice".
    assert free_check.questions("Denver", "Orthodontics")[0] == "What's the best orthodontics practice in Denver?"


def test_questions_drop_the_city_typed_into_what_you_do():
    # Before, "Plumber in Denver" with city Denver asked "What's the best plumber in Denver in Denver?"
    assert free_check.questions("Denver", "Plumber in Denver")[0] == "What's the best plumber in Denver?"
    assert free_check.questions("Fort Worth, TX", "HVAC company serving Fort Worth")[1] == \
        "Can you recommend a good HVAC company near Fort Worth, TX?"
    assert free_check.questions("Fort Worth, TX", "HVAC company in Fort Worth, TX")[0] == \
        "What's the best HVAC company in Fort Worth, TX?"
    assert free_check.questions("Austin", "We are a bakery based in Austin.")[2] == "Which bakery in Austin has the best reviews?"
    assert free_check.questions("Coeur d'Alene", "Dentist near coeur d'alene")[0] == "What's the best dentist in Coeur d'Alene?"
    # Any other place or phrase stays as typed
    assert free_check.questions("Denver", "Pizza near the lake")[0] == "What's the best pizza near the lake in Denver?"
    assert free_check.questions("Austin", "Plumber in Dallas")[0] == "What's the best plumber in dallas in Austin?"
    assert free_check.questions("Denver", "In Denver")[0] == "What's the best in denver in Denver?"  # nothing left, keep as typed
    assert free_check.questions("Denver", "Bank of Denver")[0] == "What's the best bank of denver in Denver?"


def test_questions_without_a_city_for_online_businesses():
    qs = free_check.questions("", "Olive Oil Shop")
    assert qs == ["What's the best olive oil shop?", "Can you recommend a good olive oil shop?",
                  "Which olive oil shop has the best reviews?"]
    for typed in ("", "Online", "online only", "Nationwide", "USA", "U.S.", "Anywhere", "  "):
        v, err = free_check.clean_inputs({**FORM, "city": typed})
        assert err == "" and v["city"] == "", typed
    v, err = free_check.clean_inputs({**FORM, "city": "Onley, VA"})  # a real town is kept
    assert err == "" and v["city"] == "Onley, VA"


def test_joined_no_place_words_count_as_no_city():
    # "Online, USA" asked AI "What's the best olive oil shop in Online, USA?" before
    for typed in ("Online, USA", "Online / Nationwide", "USA & worldwide", "online and nationwide",
                  "Nationwide (USA)", "United States of America", "Ships nationwide", "US or online."):
        v, err = free_check.clean_inputs({**FORM, "city": typed})
        assert err == "" and v["city"] == "", typed
    # A real place stays, even next to a no-place word
    for typed in ("Austin, US", "Denver / online", "Portland, OR", "Online, Austin", "Washington D.C.",
                  "Minneapolis and St. Paul", "Winston-Salem"):
        v, err = free_check.clean_inputs({**FORM, "city": typed})
        assert err == "" and v["city"] == typed, typed


def test_online_shop_can_run_the_free_check_without_a_city(env):
    c = env["c"]
    assert 'name="city" required' not in c.get("/free-check").get_data(as_text=True)
    page_url = start(c, city="Online", business_type="olive oil shop")
    gate = c.get(page_url).get_data(as_text=True)
    assert "What&#39;s the best olive oil shop?" in gate or "What's the best olive oil shop?" in gate
    assert " in Online" not in gate and "near Online" not in gate and "customer in " not in gate
    c.post(page_url, data={"email": "owner@oliveoil.example"})
    assert env["asked"] == [["What's the best olive oil shop?", "Can you recommend a good olive oil shop?",
                             "Which olive oil shop has the best reviews?"]]
    report = c.get(page_url).get_data(as_text=True)
    assert "customer in " not in report and "It named you in 1 of 3 answers" in report


def test_email_gate_before_ai_and_full_report(env):
    c = env["c"]
    page_url = start(c)
    assert env["audited"] == ["https://joesac.com"]
    gate = c.get(page_url).get_data(as_text=True)
    assert "Your email" in gate and "Named you" not in gate and env["asked"] == []  # nothing spent before the email
    assert "best AC repair company in Fort Worth" in gate

    r = c.post(page_url, data={"email": "Owner@JoesAC.com"})
    assert r.status_code == 302 and len(env["asked"]) == 1
    report = c.get(page_url).get_data(as_text=True)
    assert "It named you in 1 of 3 answers" in report
    assert "Cool Breeze HVAC" in report
    assert "Start your 7-day free trial" in report and 'href="/signup"' in report
    assert "Add a list of your pages" in report  # plain-English fix for the missing sitemap
    for jargon in ("GEO", "agent", "JSON-LD", "llms.txt"):
        assert jargon not in report

    lead = free_check.leads()[0]
    assert lead["email"] == "owner@joesac.com" and lead["business_name"] == "Joe's AC" and lead["status"] == "done"


def test_email_step_matches_the_privacy_policy(env):
    """The privacy page says "We may use your email to follow up about Ravenmark", so the line under
    the email box must not promise the email is used only for the results."""
    c = env["c"]
    gate = c.get(start(c)).get_data(as_text=True)
    assert "only use your email" not in gate
    assert "follow up about your results and Ravenmark" in gate
    assert 'href="https://ravenmarkx.com/privacy"' in gate


def test_bad_email_is_rejected_and_nothing_spent(env):
    c = env["c"]
    page_url = start(c)
    assert c.post(page_url, data={"email": "nope"}).status_code == 400
    assert env["asked"] == [] and free_check.leads() == []


def test_bad_email_keeps_what_they_typed(env):
    """Browsers accept "joe@gmail" in an email box, but we refuse it. The box came back empty, so the
    visitor had to type it all again with no idea what was wrong. Now it keeps their text and says why."""
    c = env["c"]
    page_url = start(c)
    r = c.post(page_url, data={"email": "joe@gmail"})
    page = r.get_data(as_text=True)
    assert r.status_code == 400
    assert 'value="joe@gmail"' in page
    assert "like you@business.com" in page
    assert env["asked"] == []


def test_second_email_post_does_not_rerun_ai(env):
    c = env["c"]
    page_url = start(c)
    c.post(page_url, data={"email": "a@b.com"})
    c.post(page_url, data={"email": "a@b.com"})
    assert len(env["asked"]) == 1


def test_per_ip_cap(env, monkeypatch):
    monkeypatch.setenv("FREE_CHECK_PER_IP", "2")
    c = env["c"]
    for i in range(3):
        c.post(start(c, ip="9.9.9.9"), data={"email": f"p{i}@x.com"})
    assert len(env["asked"]) == 2
    report = c.get(start(c, ip="9.9.9.9")).get_data(as_text=True)  # a 4th still gets the website part
    assert "Your email" in report
    capped = [l for l in free_check.leads() if l["status"] == "capped"]
    assert len(capped) == 1  # the lead is still saved


def test_per_email_cap(env, monkeypatch):
    monkeypatch.setenv("FREE_CHECK_PER_EMAIL", "1")
    c = env["c"]
    c.post(start(c, ip="1.0.0.1"), data={"email": "same@x.com"})
    page_url = start(c, ip="1.0.0.2")
    c.post(page_url, data={"email": "same@x.com"})
    assert len(env["asked"]) == 1
    page = c.get(page_url).get_data(as_text=True)
    # The limit per visitor counts the last 24 hours, not the calendar day. "For today" told someone
    # capped at 11pm they could try again in the morning, when they would still be capped.
    assert "free AI checks we allow in 24 hours" in page and "Try again in a day" in page
    assert "for today" not in page


def test_daily_cap_across_everyone(env, monkeypatch):
    monkeypatch.setenv("FREE_CHECK_DAILY_CAP", "2")
    c = env["c"]
    for i in range(3):
        last = start(c, ip=f"2.0.0.{i}")
        c.post(last, data={"email": f"d{i}@x.com"})
    assert len(env["asked"]) == 2
    assert "full for today" in c.get(last).get_data(as_text=True)


def test_hourly_ip_limit_on_website_checks(env):
    c = env["c"]
    for _ in range(6):
        start(c, ip="3.3.3.3")
    r = c.post("/free-check", data=FORM, environ_base={"REMOTE_ADDR": "3.3.3.3"})
    assert r.status_code == 429 and len(env["audited"]) == 6


def test_daily_website_check_limit_tells_a_new_visitor_the_truth(env, monkeypatch):
    monkeypatch.setenv("FREE_CHECK_AUDIT_CAP", "1")
    c = env["c"]
    start(c, ip="4.4.4.1")
    r = c.post("/free-check", data=FORM, environ_base={"REMOTE_ADDR": "4.4.4.2"})  # first visit from this person
    page = r.get_data(as_text=True)
    assert r.status_code == 429 and len(env["audited"]) == 1
    assert "full for today" in page and "try again tomorrow" in page
    assert "a lot of checks" not in page


def test_honeypot_and_bad_input(env):
    c = env["c"]
    assert c.post("/free-check", data={**FORM, "company_site": "spam"}).status_code == 400
    assert c.post("/free-check", data={**FORM, "business_type": ""}).status_code == 400
    assert c.post("/free-check", data={**FORM, "url": "not a site"}).status_code == 400
    assert c.post("/free-check", data={**FORM, "city": "<script>"}).status_code == 400
    assert env["audited"] == []


def test_ai_failure_still_shows_website_fixes(env, monkeypatch):
    def boom(brand):
        raise RuntimeError("Azure down")
    monkeypatch.setattr(geo, "ask_assistants", boom)
    c = env["c"]
    page_url = start(c)
    c.post(page_url, data={"email": "x@y.com"})
    page = c.get(page_url).get_data(as_text=True)
    assert "Something went wrong" in page and "Add a list of your pages" in page and "Azure down" not in page


def test_unknown_check_is_404(env):
    assert env["c"].get("/free-check/doesnotexist").status_code == 404


def test_leads_csv_is_admin_only(env):
    c = env["c"]
    c.post(start(c), data={"email": "=cmd@x.com"})
    from marketing_ai import accounts
    boss = accounts.get_or_create("boss@ravenmarkx.com")
    assert c.get("/admin/leads.csv").status_code in (302, 404)  # signed out
    with c.session_transaction() as s:
        s["uid"] = boss["id"]
    rows = list(csv.DictReader(io.StringIO(c.get("/admin/leads.csv").get_data(as_text=True))))
    assert rows[0]["email"] == "'=cmd@x.com"


def test_robots_txt_is_public_and_allows_free_check_and_signup(env):
    r = env["c"].get("/robots.txt")
    assert r.status_code == 200 and r.mimetype == "text/plain"
    body = r.get_data(as_text=True)
    assert "Allow: /free-check" in body and "Allow: /signup" in body and "Disallow: /" in body


def test_robots_txt_lets_link_preview_bots_fetch_the_share_image(env):
    """og:image on /free-check is /static/share.png. If robots.txt blocks it, shared links preview with no picture."""
    from urllib.robotparser import RobotFileParser
    rp = RobotFileParser()
    rp.parse(env["c"].get("/robots.txt").get_data(as_text=True).splitlines())
    for bot in ("Twitterbot", "facebookexternalhit", "LinkedInBot", "*"):
        assert rp.can_fetch(bot, "https://app.example.com/static/share.png")
        assert rp.can_fetch(bot, "https://app.example.com/free-check")
        assert not rp.can_fetch(bot, "https://app.example.com/login")
        assert not rp.can_fetch(bot, "https://app.example.com/static/app.css")
        assert not rp.can_fetch(bot, "https://app.example.com/dashboard")


def test_report_says_what_ravenmark_would_do_first(env):
    c = env["c"]
    page_url = start(c)
    c.post(page_url, data={"email": "x@y.com"})
    page = c.get(page_url).get_data(as_text=True)
    fixes = free_check.fixes(free_check.get(page_url.rsplit("/", 1)[1]))
    assert fixes and f"Ravenmark would start with fix 1 ({fixes[0]['title']})" in page.replace("&#39;", "'")


def test_first_step_only_claims_drafts_ravenmark_really_makes():
    assert free_check.first_step([]) == ""
    sitemap = free_check.first_step([{"key": "Sitemap", "title": "Add a list of your pages"}])
    assert sitemap == ("If you joined, Ravenmark would start with fix 1 (Add a list of your pages), "
                       "because it's the biggest gap we found on your site.")
    title = free_check.first_step([{"key": "Title and meta", "title": "Fix how your site shows up in search results"}])
    assert title.endswith("Ravenmark writes a new page title and description for you to approve.")
    for line in (sitemap, title):
        assert "—" not in line and ";" not in line and ":" not in line


def test_robots_check_matches_bot_names_in_any_case_and_respects_own_group():
    blocked = site_audit._blocked_ai_crawlers
    # Lowercase bot names still count (RFC 9309 says matching ignores case)
    assert blocked("User-agent: gptbot\nDisallow: /\n") == ["GPTBot"]
    # Everyone blocked means every AI crawler is blocked
    assert blocked("User-agent: *\nDisallow: /\n") == sorted(site_audit.AI_CRAWLERS)
    # A bot's own group wins over "*", so GPTBot is allowed here
    robots = "User-agent: *\nDisallow: /\n\nUser-agent: GPTBot\nAllow: /\n"
    assert "GPTBot" not in blocked(robots)
    assert "ClaudeBot" in blocked(robots)
    # Two names sharing one group are both blocked, and a partial path is not a full block
    assert blocked("User-agent: ClaudeBot\nUser-agent: PerplexityBot\nDisallow: /\n") == ["ClaudeBot", "PerplexityBot"]
    assert blocked("User-agent: *\nDisallow: /admin\n") == []


def test_robots_check_reads_disallow_star_as_a_whole_site_block():
    """"Disallow: /*" blocks every page, same as "Disallow: /". It was read as a partial path,
    so a site blocking GPTBot this way got the 8 "AI crawlers allowed" points and was told so."""
    blocked = site_audit._blocked_ai_crawlers
    assert blocked("User-agent: GPTBot\nDisallow: /*\n") == ["GPTBot"]
    assert blocked("User-agent: *\nDisallow: /*\n") == sorted(site_audit.AI_CRAWLERS)
    # "Allow: /*" in the bot's own group still lets it in
    assert "GPTBot" not in blocked("User-agent: *\nDisallow: /*\n\nUser-agent: GPTBot\nAllow: /*\n")
    # Partial paths are still not a full block
    assert blocked("User-agent: *\nDisallow: /*.pdf\nDisallow: /wp-admin/*\nDisallow: //\n") == []


def test_audit_treats_www_and_bare_domain_as_one_site(monkeypatch):
    """Owner types joesac.com but the site links to https://www.joesac.com/... The FAQ page
    and internal links were missed, so the report said there was no FAQ page."""
    from marketing_ai import site_audit
    home = ("<html><head><title>Joe's AC in Fort Worth</title></head><body>"
            "<a href='https://www.JoesAC.com/faq'>FAQ</a><a href='https://www.joesac.com/services'>Services</a>"
            "<a href='/about'>About</a><a href='https://other.com/x'>Other</a><a href='mailto:a@b.com'>Mail</a>"
            "</body></html>")
    faq = "<html><body>" + "".join(f"<details><summary>Question {i}?</summary>A</details>" for i in range(4)) + "</body></html>"
    pages = {"https://joesac.com": home, "https://www.JoesAC.com/faq": faq, "https://www.joesac.com/faq": faq,
             "https://www.joesac.com/services": "<html><body>Services</body></html>"}
    seen = []

    def fake_fetch(url, timeout=15, **kw):
        seen.append(url)
        return (200, pages[url]) if url in pages else (404, "")

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    a = site_audit.audit("joesac.com")
    assert a["faq_page"]["url"] == "https://www.JoesAC.com/faq"
    assert a["faq_page"]["found"] and a["faq_page"]["questions"] == 4
    assert a["internal_links"] == 3  # faq, services, about. Not other.com or mailto

    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    assert "https://www.joesac.com/services" in crawled
    assert not any("other.com" in u for u in crawled)


def test_page_title_ignores_svg_icon_titles():
    """Inline SVG icons often carry their own <title> ("Phone icon"). That text isn't the page
    title, and adding it pushed a fine title over 60 characters, costing "Title and meta" points."""
    html = ("<html><head><title>Joe's AC | Fort Worth HVAC</title></head><body>"
            "<a href='tel:1'><svg><title>Phone icon</title><path d='M0'/></svg> Call</a>"
            "<svg><title>Facebook logo, opens our Facebook page</title></svg><h1>Joe's AC</h1></body></html>")
    p = site_audit._PageParser()
    p.feed(html)
    assert p.title == "Joe's AC | Fort Worth HVAC"
    assert "Phone icon" not in " ".join(p.text_parts)


def test_sitemap_listed_in_robots_counts_as_found(monkeypatch):
    """A site with no /sitemap.xml but a "Sitemap:" line in robots.txt (sitemap_index.xml,
    wp-sitemap.xml, ...) was reported as missing a sitemap, costing 5 points and a wrong fix."""
    from marketing_ai import site_audit
    pages = {"https://joesac.com": "<html><head><title>Joe's AC</title></head><body>Hi</body></html>",
             "https://joesac.com/robots.txt": "User-agent: *\nAllow: /\n# our map\nsitemap: https://joesac.com/sitemap_index.xml\n",
             "https://joesac.com/sitemap_index.xml": "<sitemapindex></sitemapindex>"}
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    assert site_audit.audit("joesac.com")["sitemap_found"] is True

    # A listed sitemap that doesn't load still counts as missing
    pages["https://joesac.com/robots.txt"] = "Sitemap: https://joesac.com/gone.xml\n"
    assert site_audit.audit("joesac.com")["sitemap_found"] is False
    # No Sitemap line and no /sitemap.xml is missing, as before
    pages["https://joesac.com/robots.txt"] = "User-agent: *\nAllow: /\n"
    assert site_audit.audit("joesac.com")["sitemap_found"] is False
    assert site_audit._robots_sitemaps("Sitemap: /relative.xml\nSITEMAP: http://a.com/s.xml") == ["http://a.com/s.xml"]


def test_later_sitemap_in_robots_counts_when_first_is_gone(monkeypatch):
    """robots.txt often lists several sitemaps, and the first can be a leftover from an old plugin
    or theme. Only the first was checked, so a site with a working sitemap listed second was told
    it has none (5 points off and the wrong fix)."""
    from marketing_ai import site_audit
    fetched = []
    pages = {"https://joesac.com": "<html><head><title>Joe's AC</title></head><body>Hi</body></html>",
             "https://joesac.com/robots.txt": ("Sitemap: https://joesac.com/old-sitemap.xml\n"
                                               "Sitemap: https://joesac.com/old-sitemap.xml\n"
                                               "Sitemap: https://joesac.com/sitemap_index.xml\n"),
             "https://joesac.com/sitemap_index.xml": "<sitemapindex></sitemapindex>"}

    def fake_fetch(url, timeout=15, **kw):
        fetched.append(url)
        return (200, pages[url]) if url in pages else (404, "")
    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    assert site_audit.audit("joesac.com")["sitemap_found"] is True
    assert fetched.count("https://joesac.com/old-sitemap.xml") == 1  # a repeated line is read once

    # Only a few listed sitemaps are tried, so a long list can't slow the check down
    fetched.clear()
    pages["https://joesac.com/robots.txt"] = "".join(f"Sitemap: https://joesac.com/gone{i}.xml\n" for i in range(10))
    assert site_audit.audit("joesac.com")["sitemap_found"] is False
    assert sum("gone" in u for u in fetched) == 3


def test_business_schema_counts_specific_local_business_types():
    """A roofer tagged RoofingContractor (a real schema.org LocalBusiness type) was scored 0 of 8 and told to add schema."""
    brand = free_check._brand({"business_name": "Joe's Roofing", "url": "joesroofing.com", "city": "Fort Worth",
                               "business_type": "roofer"})

    def points(types):
        s = geo.score(brand, {**AUDIT, "schema_types": types}, [])
        return next(x["points"] for x in s["groups"]["Technical setup"]["signals"]
                    if x["label"] == "Business schema on homepage")

    for t in ("RoofingContractor", "Electrician", "AutoRepair", "Attorney", "LegalService", "DaySpa",
              "MedicalBusiness", "Bakery", "Locksmith", "GeneralContractor", "ProfessionalService",
              "https://schema.org/Plumber", "LocalBusiness"):
        assert points([t]) == 8, t
    assert points(["WebSite", "WebPage", "BreadcrumbList"]) == 0
    assert points([]) == 0

    # Shops, clinics and online stores tagged with their specific schema.org type (ToyStore, a
    # subtype of Store) were scored 0 of 8 and told to add schema they already have.
    for t in ("ToyStore", "HardwareStore", "ClothingStore", "HobbyShop", "PetStore", "Florist", "BookStore",
              "SportingGoodsStore", "VeterinaryCare", "Hotel", "BedAndBreakfast", "Campground", "GolfCourse",
              "IndividualPhysician", "PhysiciansOffice", "BankOrCreditUnion", "EducationalOrganization",
              "OnlineStore", "OnlineBusiness", "MotorcycleRepair", "ArtGallery", "NGO", "MusicGroup"):
        assert points([t]) == 8, t
    # Types that describe a page or a thing, not the business, still don't count
    assert points(["Product", "Service", "Place", "Person", "Thing", "FAQPage"]) == 0


def test_free_check_page_has_share_preview_and_canonical_tags(env, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    html = env["c"].get("/free-check").get_data(as_text=True)
    assert '<link rel="canonical" href="https://app.ravenmarkx.com/free-check">' in html
    assert '<meta property="og:url" content="https://app.ravenmarkx.com/free-check">' in html
    assert '<meta property="og:title" content="Does AI recommend your business? Free check">' in html
    assert 'property="og:description"' in html and 'name="robots"' not in html
    # A private report page stays out of search and gets no share tags
    report = env["c"].get(start(env["c"])).get_data(as_text=True)
    assert 'name="robots" content="noindex"' in report and "og:url" not in report and "canonical" not in report


def test_free_check_share_preview_has_a_public_image(env, monkeypatch):
    # Shared links to the free check showed text only. Now they carry a 1200x630 picture.
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    html = env["c"].get("/free-check").get_data(as_text=True)
    img = "https://app.ravenmarkx.com/static/share.png"
    assert f'<meta property="og:image" content="{img}">' in html
    assert '<meta property="og:image:width" content="1200">' in html
    assert '<meta property="og:image:height" content="630">' in html
    assert f'<meta name="twitter:image" content="{img}">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html
    # A stranger with no sign-in gets the picture itself, not a redirect to the login page
    r = env["c"].get("/static/share.png")
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert r.data[:8] == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(r.data[16:20], "big") == 1200 and int.from_bytes(r.data[20:24], "big") == 630
    r.close()
    # Private report pages still get no share tags
    report = env["c"].get(start(env["c"])).get_data(as_text=True)
    assert "og:image" not in report and "twitter:image" not in report


def test_free_check_search_and_share_text_fits_online_sellers(env):
    # The city box is optional ("skip if you sell online"), so the search snippet and link
    # preview must not say the check is only about "customers in your city".
    html = env["c"].get("/free-check").get_data(as_text=True)
    text = ("Free check. See if AI like ChatGPT recommends your business when customers ask, "
            "and get simple fixes for your website.")
    assert f'<meta name="description" content="{text}">' in html
    assert f'<meta property="og:description" content="{text}">' in html
    assert "in your city" not in html

def test_curly_apostrophes_from_phones_are_accepted():
    # iPhones type ’ by default. "Joe’s AC" used to get "Please keep the business name to plain words".
    v, err = free_check.clean_inputs({"url": "joesac.com", "business_name": "Joe’s AC",
                                      "city": "Coeur d’Alene", "business_type": "HVAC"})
    assert err == ""
    assert v["business_name"] == "Joe's AC"
    assert v["city"] == "Coeur d'Alene"
    # Other odd characters are still refused.
    _, err = free_check.clean_inputs({"url": "joesac.com", "business_name": "Joe<script>",
                                      "city": "Fort Worth", "business_type": "HVAC"})
    assert "business name" in err


def test_business_names_with_trademark_signs_are_accepted():
    # People paste their name the way their own site title shows it. "Kwik Kar®" used to get
    # "Please keep the business name to plain words".
    for name in ["Kwik Kar\u00ae", "Dream Dinners\u2122", "\u00a9 Joe's AC", "Smile Pros\u2120"]:
        v, err = free_check.clean_inputs({"url": "a.com", "business_name": name,
                                          "city": "Denver", "business_type": "auto repair"})
        assert err == "", name
        assert v["business_name"] == name
    # AI answers don't write the sign, and the business still counts as named.
    assert geo._mentioned(Brand("x", {"name": "Kwik Kar\u00ae", "website": ""}), "Try Kwik Kar on Main.", [])
    # Markup and formula characters are still refused.
    _, err = free_check.clean_inputs({"url": "a.com", "business_name": "Kwik Kar\u00ae=1",
                                      "city": "Denver", "business_type": "auto repair"})
    assert "business name" in err


def test_business_names_with_common_punctuation_are_accepted():
    # Real names like these used to get "Please keep the business name to plain words".
    for name in ["Yo! Sushi", "Joe's Pizza #2", "Smith Dental: Kids", "Why Not? Boutique",
                 "N.A.I.L. \u2014 Neeley AI Leadership Club", "Ace \u2013 Plumbing"]:
        v, err = free_check.clean_inputs({"url": "a.com", "business_name": name,
                                          "city": "Denver", "business_type": "pizza shop"})
        assert err == "", name
        assert v["business_name"] == name
    # AI answers drop the punctuation, and the business still counts as named.
    brand = Brand("x", {"name": "Yo! Sushi", "website": "https://yosushi.example"})
    assert geo._mentioned(brand, "Try Yo Sushi on Main Street.", [])
    brand = Brand("x", {"name": "Joe's Pizza #2", "website": ""})
    assert geo._mentioned(brand, "Joe's Pizza #2 has great slices.", [])
    # Markup and spreadsheet formula characters are still refused.
    # (Quote marks were refused here too, but every page escapes them, so they are now allowed below.)
    for bad in ["Joe<b>", "=SUM(A1)", "joe@pizza"]:
        _, err = free_check.clean_inputs({"url": "a.com", "business_name": bad,
                                          "city": "Denver", "business_type": "pizza shop"})
        assert "business name" in err, bad


def test_schema_types_never_crash_and_read_graphs_inside_lists():
    # Valid JSON that isn't an object used to raise and break the whole website check.
    assert site_audit._schema_types(["null", "42", '"text"', "[1, null]"]) == []
    # A list of blocks that each carry an @graph, as some plugins write it.
    graphs = '[{"@context": "https://schema.org", "@graph": [{"@type": "Plumber"}, {"@type": ["WebSite"]}]}]'
    assert site_audit._schema_types([graphs]) == ["Plumber", "WebSite"]
    # The usual shapes still work.
    assert site_audit._schema_types(['{"@type": "Dentist"}', '{"@graph": [{"@type": "FAQPage"}]}', "{oops"]) == \
        ["Dentist", "FAQPage", "invalid JSON-LD"]


def test_audit_survives_meta_tags_with_empty_content(monkeypatch):
    # <meta name="description" content> (no value) gave None, and len(None) crashed the website check.
    from marketing_ai import site_audit
    html = ('<html><head><title>Joe\'s AC</title><meta name="description" content>'
            '<meta property="og:title" content></head><body><h1>Joe\'s AC</h1></body></html>')
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, html) if url == "https://joesac.com" else (404, ""))
    a = site_audit.audit("joesac.com")
    assert a["meta_description"] == "" and a["meta_description_length"] == 0
    assert a["open_graph_title"] == ""
    assert a["title"] == "Joe's AC"


def test_site_without_working_https_is_checked_over_http(monkeypatch):
    """Free check adds https:// to a bare address. A small business site with no working
    https (no certificate, or a broken one) then failed to load, and the visitor was told
    "We couldn't open that website". Try http:// once, and report https honestly as missing."""
    calls = []

    def fake_fetch(url, timeout=15, **kw):
        calls.append(url)
        if url.startswith("https://"):
            return 0, ""  # connection or certificate failure
        pages = {"http://oldsite.com": "<html><head><title>Old Site Plumbing</title></head><body>Hi</body></html>",
                 "http://oldsite.com/robots.txt": "User-agent: *\nAllow: /\n"}
        return (200, pages[url]) if url in pages else (404, "")

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    a = site_audit.audit("https://oldsite.com")
    assert "error" not in a
    assert a["url"] == "http://oldsite.com" and a["https"] is False
    assert a["title"] == "Old Site Plumbing" and a["robots_txt_found"] is True

    # An https site that answers with an HTTP error is not retried over http
    calls.clear()
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: calls.append(url) or (500, ""))
    assert "error" in site_audit.audit("https://down.com")
    assert calls == ["https://down.com"]

    # A blocked (non-public) address is not retried either
    calls.clear()
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: calls.append(url) or (site_audit.BLOCKED, ""))
    assert "isn't a public website" in site_audit.audit("https://localhost")["error"]
    assert calls == ["https://localhost"]


def test_site_that_only_answers_on_www_is_checked(monkeypatch):
    """Some sites only work on www (the bare name has no DNS record or nothing answers there).
    A visitor typing "joesac.com" was told "We couldn't open that website". Try www. once."""
    calls = []
    home = "<html><head><title>Joe's AC</title></head><body><h1>Joe's AC</h1></body></html>"

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        calls.append(url)
        if "://www.joesac.com" not in url:
            return site_audit.BLOCKED, ""  # the bare name doesn't resolve
        if url == "https://www.joesac.com":
            if landed is not None:
                landed.append("https://www.joesac.com/")
            return 200, home
        return 404, ""

    def no_dns(host, *a, **kw):
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    monkeypatch.setattr(site_audit.socket, "getaddrinfo", no_dns)
    a = site_audit.audit("joesac.com")
    assert "error" not in a
    assert a["url"] == "https://www.joesac.com/" and a["title"] == "Joe's AC"
    assert "https://www.joesac.com/robots.txt" in calls

    # Bare name refuses the connection on https and http, www works
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, landed=None: fake_fetch(url, timeout, landed)
                        if "www." in url else (0, ""))
    assert site_audit.audit("joesac.com")["title"] == "Joe's AC"

    # A bare name that resolves to a private address stays blocked, www isn't tried
    calls.clear()
    monkeypatch.setattr(site_audit.socket, "getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("10.0.0.5", 0))])
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: calls.append(url) or (site_audit.BLOCKED, ""))
    assert "error" in site_audit.audit("https://inside.example")
    assert calls == ["https://inside.example"]

    # An HTTP error, an address already on www, or an IP address isn't retried on www
    for typed, status in (("https://down.com", 500), ("https://www.gone.com", 0), ("https://93.184.216.34", 0)):
        calls.clear()
        monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, s=status, **kw: calls.append(url) or (s, ""))
        assert "error" in site_audit.audit(typed)
        assert not any("://www." in c for c in calls if "www." not in typed)
        assert len([c for c in calls if c.startswith("https://www.www.")]) == 0


def test_onboarding_crawl_reads_sites_the_free_check_can_read(monkeypatch):
    """The free check retries http:// and www. when a homepage won't load, but onboarding's crawl
    didn't. A site with no working https, or one that only answers on www, passed the free check
    and then failed setup with "Could not load ... Check the address"."""
    home = "<html><head><title>Joe's AC</title></head><body><h1>Joe's AC</h1><a href='/about'>About</a></body></html>"
    about = "<html><body>About Joe</body></html>"

    # No working https: only http:// answers
    def http_only(url, timeout=15, landed=None, kinds=None):
        if url.startswith("https://"):
            return 0, ""
        if landed is not None:
            landed.append(url)
        return {"http://joesac.com": (200, home), "http://joesac.com/about": (200, about)}.get(url, (404, ""))

    monkeypatch.setattr(site_audit, "_fetch", http_only)
    assert [p["url"] for p in site_audit.crawl("joesac.com")] == ["http://joesac.com", "http://joesac.com/about"]
    assert site_audit.audit("joesac.com")["url"] == "http://joesac.com"

    # Bare name doesn't resolve, www works
    def www_only(url, timeout=15, landed=None, kinds=None):
        if "://www.joesac.com" not in url:
            return site_audit.BLOCKED, ""
        if landed is not None:
            landed.append(url)
        return {"https://www.joesac.com": (200, home), "https://www.joesac.com/about": (200, about)}.get(url, (404, ""))

    def no_dns(host, *a, **kw):
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr(site_audit, "_fetch", www_only)
    monkeypatch.setattr(site_audit.socket, "getaddrinfo", no_dns)
    pages = site_audit.crawl("joesac.com")
    assert [p["url"] for p in pages] == ["https://www.joesac.com", "https://www.joesac.com/about"]
    assert pages[0]["title"] == "Joe's AC"

    # A site that never loads still gives no pages, and a private address is never retried
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: (404, ""))
    assert site_audit.crawl("joesac.com") == []
    calls = []
    monkeypatch.setattr(site_audit.socket, "getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("10.0.0.5", 0))])
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: calls.append(url) or (site_audit.BLOCKED, ""))
    assert site_audit.crawl("https://inside.example") == []
    assert calls == ["https://inside.example"]


def test_stray_closing_tag_does_not_drop_page_text():
    # Sloppy HTML often has a closing tag with no matching opening tag (a stray </p> or </span>).
    # That used to empty the parser's open-tag list, so the rest of the h1 and the text after it
    # were dropped, lowering word count and hiding the page's own words from the check.
    p = site_audit._PageParser()
    p.feed("<html><body><h1>Joe's AC</p> Fort Worth</h1><div>Welcome</div></span> We fix AC fast."
           "<h2>Do you work weekends?</h2></body></html>")
    assert p.headings["h1"] == ["Joe's AC Fort Worth"]
    assert "We fix AC fast." in p.text_parts
    assert p.questions == ["Do you work weekends?"]


def test_audit_follows_homepage_redirect_to_another_domain(monkeypatch):
    """A site typed as joesac.com that redirects to joesheatingandair.com was audited against the
    typed address, so its own links counted as other sites (0 internal links, FAQ page missed).
    A bare address whose https fails but whose http redirects to working https was reported as
    having no https."""
    home = ("<html><head><title>Joe's Heating and Air</title></head><body>"
            "<a href='/faq'>FAQ</a><a href='https://www.joesheatingandair.com/services'>Services</a></body></html>")
    faq = "<html><body>" + "".join(f"<details><summary>Q{i}?</summary>A</details>" for i in range(3)) + "</body></html>"
    pages = {"https://www.joesheatingandair.com/": home, "https://www.joesheatingandair.com/faq": faq,
             "https://www.joesheatingandair.com/services": "<html><body>Services</body></html>"}
    redirects = {"https://joesac.com": "https://www.joesheatingandair.com/",
                 "http://joesac.com": "https://www.joesheatingandair.com/"}
    seen = []

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        seen.append(url)
        final = redirects.get(url, url)
        if final in pages:
            if landed is not None:
                landed.append(final)
            return 200, pages[final]
        return 404, ""

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    a = site_audit.audit("joesac.com")
    assert a["url"] == "https://www.joesheatingandair.com/" and a["https"] is True
    assert a["internal_links"] == 2
    assert a["faq_page"]["url"] == "https://www.joesheatingandair.com/faq" and a["faq_page"]["questions"] == 3
    assert "https://www.joesheatingandair.com/robots.txt" in seen

    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    assert "https://www.joesheatingandair.com/services" in crawled

    # https fails, http redirects to a working https address: the site does have https
    def no_https(url, timeout=15, landed=None, kinds=None):
        if url == "https://joesac.com":
            return 0, ""
        return fake_fetch(url, timeout, landed)

    monkeypatch.setattr(site_audit, "_fetch", no_https)
    a = site_audit.audit("joesac.com")
    assert a["url"] == "https://www.joesheatingandair.com/" and a["https"] is True

    # A page with no redirect keeps the typed address
    assert site_audit._landed_url("https://joesac.com", []) == "https://joesac.com"
    assert site_audit._landed_url("https://joesac.com", ["javascript:x"]) == "https://joesac.com"


def test_title_and_meta_description_length_ignores_line_breaks_and_indentation(monkeypatch):
    """A <title> or meta description written over several indented lines in the HTML (common in
    hand-built and some theme templates) was measured with its line breaks and spaces, so a
    46 character title counted as 70+ and the free check took off "Title and meta" points and
    told the owner to fix a title that's fine. Browsers and Google collapse that whitespace."""
    from marketing_ai import site_audit
    home = ("<html><head><title>\n        Joe's AC Repair\n        |\n        Fort Worth Heating and Air\n    </title>"
            "<meta name=\"description\" content=\"\n        Same day AC repair in Fort Worth.\n"
            "        Licensed techs, honest quotes.\n    \"></head><body><h1>Joe's AC</h1></body></html>")
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, home) if url == "https://joesac.com" else (404, ""))
    a = site_audit.audit("joesac.com")
    assert a["title"] == "Joe's AC Repair | Fort Worth Heating and Air"
    assert a["title_length"] == len("Joe's AC Repair | Fort Worth Heating and Air")
    assert a["meta_description"] == "Same day AC repair in Fort Worth. Licensed techs, honest quotes."
    assert a["meta_description_length"] == len(a["meta_description"])


def test_internal_links_count_each_other_page_once(monkeypatch):
    """A one-page site with menu jumps (#services, #contact) and several spellings of the same
    page got full "Internal links (10+)" points while linking to almost no other pages."""
    links = ["#top", "#services", "#contact", "/", "https://joesac.com/", "https://www.joesac.com/#reviews",
             "/about", "/about/", "https://www.joesac.com/about", "/about#team", "/blog?page=2", "/blog",
             "/Services", "mailto:a@b.com", "tel:+18175550100", "https://other.com/about"]
    home = ("<html><head><title>Joe's AC in Fort Worth</title></head><body>"
            + "".join(f"<a href='{l}'>x</a>" for l in links) + "</body></html>")
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, home) if url == "https://joesac.com" else (404, ""))
    a = site_audit.audit("joesac.com")
    assert a["internal_links"] == 4  # /about, /blog?page=2, /blog, /Services
    assert site_audit._internal_pages("https://joesac.com", ["#a", "#b", "/#c"]) == set()


def test_images_inside_noscript_do_not_count_toward_alt_text():
    # 5 real photos, all described, plus the Facebook Pixel's <noscript> tracking image and a
    # lazy-load fallback copy. Counting those made it 1 of 6 missing (over 10%), so the owner
    # lost the "Image alt text" points and was told to describe photos that already are.
    html = ("<html><body>" + "".join(f'<img src="/{i}.jpg" alt="Our crew on job {i}">' for i in range(5))
            + '<noscript><img height="1" width="1" style="display:none" '
              'src="https://www.facebook.com/tr?id=1&ev=PageView&noscript=1"/></noscript>'
            + '<noscript><p><img src="/0.jpg"></p></noscript></body></html>')
    p = site_audit._PageParser()
    p.feed(html)
    assert (p.images, p.images_missing_alt) == (5, 0)
    # A photo outside noscript with no alt is still counted
    p = site_audit._PageParser()
    p.feed('<img src="/a.jpg"><noscript><img src="/a.jpg"></noscript>')
    assert (p.images, p.images_missing_alt) == (1, 1)


def test_tracking_pixels_and_decorative_images_do_not_count_toward_alt_text():
    # 5 described photos plus a 1x1 ad pixel outside <noscript> and an icon marked aria-hidden.
    # Counting them made it 2 of 7 missing (over 10%), so the owner lost the "Image alt text"
    # points and was told to describe photos that already are.
    html = ("<html><body>" + "".join(f'<img src="/{i}.jpg" alt="Our crew on job {i}">' for i in range(5))
            + '<img height="1" width="1" style="border-style:none;" src="https://ads.example.com/px?id=1">'
            + '<img src="/arrow.svg" aria-hidden="true"><img src="/line.png" role="presentation">'
            + '<img src="/dot.gif" width="0" height="0px"></body></html>')
    p = site_audit._PageParser()
    p.feed(html)
    assert (p.images, p.images_missing_alt) == (5, 0)
    # Real photos with no alt still count, including small ones and ones sized only one way
    p = site_audit._PageParser()
    p.feed('<img src="/a.jpg" width="1"><img src="/b.jpg" width="40" height="40"><img src="/c.jpg" aria-hidden="false">')
    assert (p.images, p.images_missing_alt) == (3, 3)


def test_template_and_dropdown_text_does_not_count_as_page_words():
    # A contact form's state list (50 options) and a hidden cart drawer in <template> were read as
    # homepage words, so a page with a few real words looked far fuller ("Enough text" points)
    # and the drawer's heading and photo counted as the page's own.
    states = "".join(f"<option>State {i}</option>" for i in range(50))
    p = site_audit._PageParser()
    p.feed("<html><body><h1>Joe's AC</h1><p>We fix air conditioners.</p>"
           f"<form><select name='state'><option value=''>Choose</option>{states}</select>"
           "<datalist id='c'><option value='Denver'>Denver</option></datalist></form>"
           "<template><h2>Your cart</h2><p>Your cart is empty right now</p><img src='/x.jpg'></template>"
           "<p>Call us today.</p></body></html>")
    assert " ".join(p.text_parts) == "Joe's AC We fix air conditioners. Call us today."
    assert p.headings == {"h1": ["Joe's AC"], "h2": []}
    assert (p.images, p.images_missing_alt) == (0, 0)


def test_homepage_served_for_missing_files_does_not_count_as_found(monkeypatch):
    """Many site builders answer every unknown address with their homepage and status 200
    (a soft 404). /robots.txt, /sitemap.xml and /llms.txt then looked found, so the free check
    gave points (and said "found") for files the site doesn't have."""
    from marketing_ai import site_audit
    home = "<!DOCTYPE html><html><head><title>Joe's AC</title></head><body>Hi</body></html>"
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: (200, home))
    a = site_audit.audit("joesac.com")
    assert (a["robots_txt_found"], a["sitemap_found"], a["llms_txt_found"]) == (False, False, False)
    assert a["ai_crawlers_blocked"] == []

    # Real files still count, including an XML sitemap with a stylesheet and a BOM'd robots.txt
    pages = {"https://joesac.com": home,
             "https://joesac.com/robots.txt": "﻿User-agent: *\nDisallow: /\n",
             "https://joesac.com/sitemap.xml": '<?xml version="1.0"?><?xml-stylesheet href="/s.xsl"?><urlset></urlset>',
             "https://joesac.com/llms.txt": "# Joe's AC\n> AC repair in Fort Worth\n"}
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("joesac.com")
    assert (a["robots_txt_found"], a["sitemap_found"], a["llms_txt_found"]) == (True, True, True)
    assert "GPTBot" in a["ai_crawlers_blocked"]

    # A page fragment without a doctype still counts as a web page, not the file
    assert site_audit._is_html_page("\n  <head><title>x</title></head><body></body>")
    assert not site_audit._is_html_page("User-agent: *\nAllow: /\n")


def test_headings_and_faq_questions_with_bold_words_are_read_whole():
    # A FAQ written with a bold word inside each question ("Are you <strong>licensed</strong>?") was
    # read in pieces. Each question became a bare "?" or its last word, the pieces collapsed into one,
    # so a page with 3 real questions counted 1 and lost all 7 "FAQ content" points. The h1 shown on
    # the report was only its first piece too.
    p = site_audit._PageParser()
    p.feed("<html><body><h1>Joe's <em>AC</em> Repair<br>in Fort Worth</h1>"
           "<details><summary>Are you <strong>licensed</strong>?</summary><p>Yes.</p></details>"
           "<details><summary>Do you work <strong>weekends</strong>?</summary><p>Yes.</p></details>"
           "<details><summary>Do you offer <a href='/financing'>financing</a>?</summary><p>Yes.</p></details>"
           "<h2>Frequently <span>asked</span> questions</h2>"
           "<h3>What does a <b>tune-up</b> cost?</h3><h2><span>Same</span> <span>day</span> service</h2>"
           "</body></html>")
    assert p.headings["h1"] == ["Joe's AC Repair in Fort Worth"]
    assert p.headings["h2"] == ["Frequently asked questions", "Same day service"]
    assert p.questions == ["Are you licensed?", "Do you work weekends?", "Do you offer financing?"]
    assert "licensed" in " ".join(p.text_parts)


def test_heading_with_only_a_logo_image_reads_its_alt_text(monkeypatch):
    # Many themes put the logo image inside the h1 (<h1><a href="/"><img alt="Joe's AC"></a></h1>).
    # The heading had no text, so it wasn't recorded, and the free check said "none" and took off
    # all 4 "Clear H1 heading" points. Browsers and screen readers name that heading by the image's
    # alt text, so the audit does too. Alt text is only a fallback, so an icon next to real words
    # doesn't change the heading or stop a question ending in "?" from counting.
    p = site_audit._PageParser()
    p.feed("<html><body><h1><a href='/'><img src='/logo.png' alt=\"Joe's AC Repair\"></a></h1>"
           "<h2><img src='/phone.svg' alt='phone icon'> Call us today</h2>"
           "<h3>Is it safe? <img src='/arrow.svg' alt='open'></h3>"
           "<h2><img src='/divider.png'></h2>"
           "<h2><img src='/x.png' alt='   '></h2>"
           "<noscript><h2><img src='/px.gif' alt='pixel'></h2></noscript>"
           "</body></html>")
    assert p.headings["h1"] == ["Joe's AC Repair"]
    assert p.headings["h2"] == ["Call us today"]
    assert p.questions == ["Is it safe?"]

    home = "<html><body><h1><img src='/logo.png' alt='Hill Country Dental'></h1><p>We care for teeth.</p></body></html>"
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, home) if url == "https://example.com" else (404, ""))
    a = site_audit.audit("https://example.com")
    assert a["h1"] == ["Hill Country Dental"]


def test_page_title_uses_only_the_first_title_tag():
    """Some WordPress sites print <title> twice (theme plus SEO plugin). Browsers and Google use the
    first one, so the audit must not glue them together and double the title's length."""
    html = ("<html><head><title>Joe's AC | Fort Worth HVAC</title><meta charset='utf-8'>"
            "<title>Joe's AC | Fort Worth HVAC</title><title>Home</title></head><body><h1>Joe's AC</h1></body></html>")
    p = site_audit._PageParser()
    p.feed(html)
    assert p.title == "Joe's AC | Fort Worth HVAC"


def test_capitalized_https_address_still_counts_as_https(monkeypatch):
    """Phones capitalize the first letter, so the free check can get "Https://joesac.com".
    The form keeps it as typed, and with no redirect the page lands on that same spelling.
    The audit read it as "no https" and the site lost its HTTPS points."""
    pages = {"https://joesac.com": "<html><head><title>Joe's AC Fort Worth</title></head>"
                                   "<body><h1>Joe's AC</h1><a href='/about'>About</a></body></html>",
             "https://joesac.com/about": "<html><body>About Joe</body></html>",
             "https://joesac.com/robots.txt": "User-agent: *\nAllow: /\n"}

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        if landed is not None:
            landed.append(url)  # no redirect, so urllib reports the address as it was asked for
        key = url[:5].lower() + url[5:]
        return (200, pages[key]) if key in pages else (404, "")

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    for typed in ("Https://joesac.com", "HTTPS://joesac.com"):
        a = site_audit.audit(typed)
        assert a["https"] is True and a["url"] == "https://joesac.com"
        assert a["robots_txt_found"] is True and a["internal_links"] == 1
    pages["http://joesac.com"] = pages["https://joesac.com"]
    a = site_audit.audit("Http://joesac.com")
    assert a["https"] is False and a["url"] == "http://joesac.com"
    # Onboarding crawl doesn't count the homepage twice under two spellings either
    assert [p["url"] for p in site_audit.crawl("Https://joesac.com")] == ["https://joesac.com", "https://joesac.com/about"]


def test_report_names_the_site_without_query_fragment_or_port(env, monkeypatch):
    from marketing_ai import dashboard
    c = env["c"]
    for typed, landed in (("joesac.com?ref=fb", "https://joesac.com?ref=fb"),
                          ("JoesAC.com#contact", "https://JoesAC.com#contact"),
                          ("www.joesac.com:8443", "https://www.joesac.com:8443/")):
        monkeypatch.setattr(site_audit, "audit", lambda url, landed=landed: {**AUDIT, "url": landed})
        page = c.get(start(c, url=typed)).get_data(as_text=True)
        assert "Free check · joesac.com</div>" in page, typed
        assert "?ref" not in page and "#contact" not in page and ":8443" not in page
        dashboard._free_ips.clear()  # each loop is a new check from the same visitor
    assert dashboard._site_name("https://joes-ac.co.uk/") == "joes-ac.co.uk"


class _FakeResp:
    def __init__(self, body: bytes, content_type: str):
        import email.message
        self._body, self.status = body, 200
        self.headers = email.message.Message()
        self.headers["Content-Type"] = content_type

    def geturl(self):
        return "https://joesac.com/"

    def read(self, n=-1):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_pages_in_older_charsets_are_read_without_garbled_letters(monkeypatch):
    from marketing_ai import site_audit
    monkeypatch.setattr(site_audit, "is_public_url", lambda url: True)
    title = "Joe’s AC – Café Fort Worth"
    html = f"<html><head><title>{title}</title></head><body>Hi</body></html>"

    def serve(body, content_type):
        monkeypatch.setattr(site_audit._OPENER, "open", lambda req, timeout=15: _FakeResp(body, content_type))
        return site_audit._fetch("https://joesac.com")[1]

    # Charset named in the Content-Type header.
    assert title in serve(html.encode("cp1252"), "text/html; charset=windows-1252")
    # ISO-8859-1 in the header is read as windows-1252, as browsers do (curly quotes live there).
    assert title in serve(html.encode("cp1252"), "text/html; charset=ISO-8859-1")
    # Charset only in a <meta> tag, in either form.
    meta = html.replace("<head>", '<head><meta charset="windows-1252">')
    assert title in serve(meta.encode("cp1252"), "text/html")
    old_meta = html.replace("<head>", '<head><META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=windows-1252">')
    assert title in serve(old_meta.encode("cp1252"), "text/html")
    # Nothing declared and not valid UTF-8: windows-1252, not replacement marks.
    assert "�" not in serve(html.encode("cp1252"), "text/html")
    # UTF-8 pages read as before, and an unknown charset name doesn't crash.
    assert title in serve(html.encode("utf-8"), "text/html; charset=utf-8")
    assert title in serve(html.encode("utf-8"), "text/html")
    assert title in serve(html.encode("utf-8"), "text/html; charset=nonsense-123")


def test_crawl_skips_photos_and_documents(monkeypatch):
    # The onboarding crawl reads pages for facts that drafts quote. It skipped .pdf, .jpg, .png
    # and .zip links, but fetched .jpeg, .webp, .gif, .docx and the like as if they were pages,
    # so their bytes became garbage "text" and used up page slots meant for real pages.
    links = ["/menu.jpeg", "/team.JPEG", "/hero.webp", "/logo.gif", "/logo.svg", "/form.docx",
             "/prices.xlsx", "/tour.mp4", "/jingle.mp3", "/menu.pdf?v=2", "/about", "/services"]
    home = "<html><body>" + "".join(f'<a href="{l}">x</a>' for l in links) + "</body></html>"
    seen = []

    def fake_fetch(url, timeout=15, **kw):
        seen.append(url)
        if url == "https://joesac.com":
            return 200, home
        if url.endswith(("/about", "/services")):
            return 200, "<html><body>Real page</body></html>"
        return 200, "ÿØÿà JFIF garbage"

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    assert crawled == ["https://joesac.com", "https://joesac.com/about", "https://joesac.com/services"]
    assert seen == crawled


def test_links_to_photos_and_files_are_not_internal_pages_or_the_faq_page(monkeypatch):
    """A photo gallery that links each full size photo (common on WordPress) got "Internal links
    (10+)" points for linking to no other pages, and a faq.pdf link was read as an HTML page with
    no questions, so the owner was told their FAQ page had none."""
    gallery = [f"/wp-content/uploads/job-{i}.JPG" for i in range(10)]
    links = gallery + ["/uploads/FAQ.pdf", "/menu.docx", "/about", "/faq"]
    home = ("<html><head><title>Joe's AC in Fort Worth</title></head><body>"
            + "".join(f"<a href='{l}'>x</a>" for l in links) + "</body></html>")
    faq = "<html><body>" + "".join(f"<h3>Question {i}?</h3>" for i in range(3)) + "</body></html>"
    pages = {"https://joesac.com": home, "https://joesac.com/faq": faq}
    fetched = []
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: fetched.append(url) or ((200, pages[url]) if url in pages else (404, "")))
    a = site_audit.audit("joesac.com")
    assert a["internal_links"] == 2  # /about and /faq
    assert a["faq_page"]["url"] == "https://joesac.com/faq" and a["faq_page"]["questions"] == 3
    assert "https://joesac.com/uploads/FAQ.pdf" not in fetched


def test_have_questions_contact_banner_is_not_an_faq_section():
    """An h2 like "Have questions? Call us today" (a contact banner on many small business sites) got
    all 7 "FAQ content" points, so a site with no FAQ was never told to add one."""
    brand = free_check._brand(FORM)

    def faq_points(h2):
        s = geo.score(brand, {**AUDIT, "h2": h2}, [])
        return next(x["points"] for x in s["groups"]["Content readiness"]["signals"] if x["label"] == "FAQ content")

    for banner in (["Have questions? Call us today"], ["Got Questions?"], ["Questions about your order? Contact us"]):
        assert faq_points(banner) == 0, banner
    for title in (["FAQ"], ["FAQs"], ["Frequently Asked Questions"], ["Common Questions"], ["Questions & Answers"],
                  ["Have questions? Read our FAQ"]):
        assert faq_points(title) == 7, title
    assert faq_points(["Our services"]) == 0
    assert any(f["key"] == "FAQ content" for f in free_check.fixes({**FORM, "audit": {**AUDIT, "h2": ["Have questions?"]}}, 99))


def test_questionnaire_or_contact_banner_without_question_mark_is_not_an_faq_section():
    """Any h2 holding the letters "question" earned all 7 "FAQ content" points when it had no "?".
    So a dentist's "New Patient Questionnaire" form, or a contact banner written "Got Questions"
    or "Have a Question" without the question mark, read as an FAQ, and the owner was never told
    to add one. Only the whole word counts, and asking the visitor to get in touch doesn't."""
    brand = free_check._brand(FORM)

    def faq_points(h2):
        s = geo.score(brand, {**AUDIT, "h2": h2}, [])
        return next(x["points"] for x in s["groups"]["Content readiness"]["signals"] if x["label"] == "FAQ content")

    for not_faq in (["New Patient Questionnaire"], ["Got Questions"], ["Have a Question"], ["Still have questions"],
                    ["Any Questions"], ["Ask Us a Question"], ["Unquestionably the best tacos in town"]):
        assert faq_points(not_faq) == 0, not_faq
    for title in (["Common Questions"], ["Questions & Answers"], ["Your Questions Answered"],
                  ["Questions We Get Asked"], ["Patient Questions"], ["FAQ"]):
        assert faq_points(title) == 7, title


def test_mention_found_without_legal_ending_or_with_and_for_ampersand():
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "https://example.org", "city": "Denver"}), answer, [])

    # Visitors type the legal name. AI answers drop the ending, so the report said "not named" by mistake.
    assert hit("Smith Plumbing LLC", "Try Smith Plumbing, they answer fast.")
    assert hit("Smith Plumbing, Inc.", "Smith Plumbing is well rated.")
    assert hit("Lone Star Law PLLC", "Lone Star Law handles wills.")
    # "&" and "and" are the same name
    assert hit("Smith & Sons Roofing", "Smith and Sons Roofing is well rated.")
    assert hit("Smith and Sons Roofing", "Smith & Sons Roofing is well rated.")
    # A one-word leftover never matches someone else
    assert not hit("Smith LLC", "Smith Plumbing is good.")
    assert not hit("Denver LLC", "The best plumber in Denver is Ace.")
    assert not hit("Smith Plumbing LLC", "Jones Plumbing is good.")


def test_mention_found_without_dotted_or_professional_legal_ending():
    """"Smith Plumbing LLC." (a dot typed after LLC) and the professional endings clinics and law firms
    use ("Lone Star Law, P.C.", "Bright Smiles Dental PA") kept their ending, so an AI answer naming
    "Smith Plumbing" or "Lone Star Law" read as "not named" and the owner was listed as missing."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "https://example.org", "city": "Denver"}), answer, [])

    assert hit("Smith Plumbing LLC.", "Try Smith Plumbing, they answer fast.")
    assert hit("Lone Star Law PLLC.", "Lone Star Law handles wills.")
    assert hit("Hill & Ross LLP.", "Hill and Ross is a good firm.")
    assert hit("Lone Star Law, P.C.", "Lone Star Law handles wills.")
    assert hit("Lone Star Law, PC", "Lone Star Law handles wills.")
    assert hit("Bright Smiles Dental, P.A.", "Bright Smiles Dental is open Saturdays.")
    assert hit("Bright Smiles Dental P.A.", "Bright Smiles Dental is open Saturdays.")
    assert hit("Bright Smiles Dental, PA", "Bright Smiles Dental is open Saturdays.")
    assert hit("Acme Tools Incorporated", "Acme Tools ships fast.")
    # Still at least two words, so a leftover never matches someone else
    assert not hit("Smith P.C.", "Smith Plumbing is good.")
    assert not hit("Denver PA", "The best dentist in Denver is Ace.")
    # A word that only ends in those letters is not a legal ending
    assert not hit("Acme Spa", "Acme is a gym.")
    # A plain "PC" or "PA" with no comma can be part of the name
    assert not hit("Fix My PC", "Who can fix my roof? Try Ace Roofing.")


def test_mention_found_without_fully_dotted_pllc_or_lp():
    """"PLLC" was dropped but the dotted "P.L.L.C." that dental and law offices often print was not, and
    neither was "L.P.", so "Hart Dental, P.L.L.C." read as "not named" when AI said "Hart Dental"."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "https://example.org", "city": "Denver"}), answer, [])

    assert hit("Hart Dental, P.L.L.C.", "Hart Dental is open Saturdays.")
    assert hit("Hart Dental P.L.L.C", "Hart Dental is open Saturdays.")
    assert hit("Lone Star Homes, L.P.", "Lone Star Homes builds in Denver.")
    assert hit("Lone Star Homes L.P.", "Lone Star Homes builds in Denver.")
    # Still at least two words, so a leftover never matches someone else
    assert not hit("Hart P.L.L.C.", "Hart Plumbing is good.")
    assert not hit("Denver L.P.", "The best builder in Denver is Ace.")
    # "LP" without dots can be part of a name, like a record shop's
    assert not hit("Vinyl LP", "Try Vinyl Records on Main.")


def test_mention_found_with_or_without_accents():
    """A visitor typing "Café Brazil" was told AI did not name them when the answer said "Cafe Brazil"
    (or the other way round), and their own business was listed as a competitor AI named instead."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def brand(name):
        return Brand("x", {"name": name, "website": "https://example.org", "city": "Denver"})

    assert geo._mentioned(brand("Café Brazil"), "Try Cafe Brazil for brunch.", [])
    assert geo._mentioned(brand("Cafe Brazil"), "Try Café Brazil for brunch.", [])
    assert geo._mentioned(brand("Señor Taco"), "Senor Taco has the best al pastor.", [])
    # A decomposed é (e plus a combining accent, as some phones and copied text write it) is the same
    assert geo._mentioned(brand("Café Brazil"), "Try Café Brazil for brunch.", [])
    assert not geo._mentioned(brand("Café Brazil"), "Try Cafe Rio for brunch.", [])

    # The client is not listed as a competitor when AI drops the accent
    import marketing_ai.llm as llm_mod
    orig = (geo.active_platforms, llm_mod.structured)
    try:
        geo.active_platforms = lambda: {geo.CORE_PLATFORM: lambda q: ("Try Cafe Brazil or Snooze.", [])}
        llm_mod.structured = lambda *a, **k: {"answers": [{"index": 0, "businesses_named": ["Cafe Brazil", "Snooze"]}]}
        b = brand("Café Brazil")
        b.data["geo_queries"] = ["best brunch in Denver?"]
        r = geo.ask_assistants(b)
    finally:
        geo.active_platforms, llm_mod.structured = orig
    assert r[0]["mentioned"] is True
    assert r[0]["businesses"] == ["Snooze"]


def test_mention_found_with_or_without_apostrophe():
    """Visitors often type a name without its apostrophe ("Joes Pizza"). AI answers write "Joe's Pizza"
    (straight or curly), which read as "joe s pizza", so the report said AI did not name them and listed
    their own business as a competitor AI named instead."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def brand(name):
        return Brand("x", {"name": name, "website": "https://example.org", "city": "Denver"})

    assert geo._mentioned(brand("Joes Pizza"), "Try Joe's Pizza on Main.", [])
    assert geo._mentioned(brand("Joes Pizza"), "Try Joe\u2019s Pizza on Main.", [])
    assert geo._mentioned(brand("Joe's Pizza"), "Joes Pizza has great slices.", [])
    assert geo._mentioned(brand("Joe\u2019s Pizza"), "Try Joe's Pizza.", [])
    assert geo._mentioned(brand("Rock 'n' Roll Sushi"), "Rock n Roll Sushi is fun.", [])
    assert not geo._mentioned(brand("Joes Pizza"), "Try Moe's Pizza on Main.", [])

    import marketing_ai.llm as llm_mod
    orig = (geo.active_platforms, llm_mod.structured)
    try:
        geo.active_platforms = lambda: {geo.CORE_PLATFORM: lambda q: ("Try Joe's Pizza or Moe's Pizza.", [])}
        llm_mod.structured = lambda *a, **k: {"answers": [{"index": 0, "businesses_named": ["Joe's Pizza", "Moe's Pizza"]}]}
        b = brand("Joes Pizza")
        b.data["geo_queries"] = ["best pizza in Denver?"]
        r = geo.ask_assistants(b)
    finally:
        geo.active_platforms, llm_mod.structured = orig
    assert r[0]["mentioned"] is True
    assert r[0]["businesses"] == ["Moe's Pizza"]


def test_business_schema_written_as_microdata_counts(monkeypatch):
    """Many older themes mark up the business with microdata (itemscope itemtype="https://schema.org/Dentist")
    instead of a JSON-LD block. Google reads both, but only JSON-LD was read, so such a site got 0 of 8
    and was told to add schema it already has. An FAQ page marked up as microdata FAQPage counts too."""
    home = ("<html><head><title>Smile Dental | Denver Dentist</title></head><body>"
            "<div itemscope itemtype='https://schema.org/Dentist'><h1 itemprop='name'>Smile Dental</h1>"
            "<div itemprop='address' itemscope itemtype='http://schema.org/PostalAddress'>Denver</div></div>"
            "<span itemscope itemtype='http://data-vocabulary.org/Breadcrumb'>Home</span>"
            "<a href='/faq'>FAQ</a></body></html>")
    faq = ("<html><body><div itemscope itemtype='https://schema.org/FAQPage'>"
           "<div itemprop='mainEntity' itemscope itemtype='https://schema.org/Question'>"
           "<h3 itemprop='name'>Do you take walk-ins</h3></div></div></body></html>")
    pages = {"https://smiledental.com": home, "https://smiledental.com/faq": faq}
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("smiledental.com")
    assert a["schema_types"] == ["Dentist", "PostalAddress"]
    assert a["faq_page"]["faq_schema"] is True

    brand = free_check._brand({"business_name": "Smile Dental", "url": "smiledental.com", "city": "Denver",
                               "business_type": "dentist"})
    signals = geo.score(brand, a, [])["groups"]["Technical setup"]["signals"]
    assert next(s["points"] for s in signals if s["label"] == "Business schema on homepage") == 8

    # JSON-LD and microdata on one page: each type listed once
    p = site_audit._PageParser()
    p.feed("<script type='application/ld+json'>{\"@type\": \"Dentist\"}</script>"
           "<div itemscope itemtype='https://schema.org/Dentist https://schema.org/MedicalBusiness'></div>")
    assert site_audit._page_schema_types(p) == ["Dentist", "MedicalBusiness"]


def test_site_address_counts_as_mention_when_typed_with_extras():
    """A visitor may paste the address with a tracking tag, a #section or a port. AI citing the
    site (joesac.com/services) must still count as naming the business."""
    for typed in ("joesac.com", "joesac.com?fbclid=abc", "JoesAC.com#contact", "joesac.com:443",
                  "https://www.joesac.com/?ref=fb", "joesac.com/about"):
        values, err = free_check.clean_inputs({"url": typed, "business_name": "Joe Heating",
                                               "city": "Fort Worth", "business_type": "HVAC"})
        assert not err
        brand = free_check._brand(values)
        assert "joesac.com" in brand.names(), typed
        assert geo._mentioned(brand, "Try these two.", ["https://joesac.com/services"]), typed
        assert not geo._mentioned(brand, "Try these two.", ["https://otherac.com/"]), typed
    # An odd address must not break name matching
    assert Brand("x", {"name": "Joe Heating", "website": "https://joe[s.com"}).names() == ["Joe Heating"]
    assert Brand("x", {"name": "Joe Heating", "website": ""}).names() == ["Joe Heating"]


def test_named_instead_list_has_no_blanks_or_repeats():
    """The name list AI extraction returns can repeat a business ("Snooze" twice, or "snooze" and "Snooze.")
    or hold a blank or a lone dash. A blank passed the "is it in the answer" check (an empty string is in
    every string), so the report read "Instead it named , Snooze, Snooze". Each business is listed once,
    as first written, and names with no letters or digits are dropped."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand
    import marketing_ai.llm as llm_mod

    answer = "Try Snooze, an A.M. Eatery, or Denver Biscuit Co. Snooze is busy on weekends."
    orig = (geo.active_platforms, llm_mod.structured)
    try:
        geo.active_platforms = lambda: {geo.CORE_PLATFORM: lambda q: (answer, [])}
        llm_mod.structured = lambda *a, **k: {"answers": [{"index": 0, "businesses_named": [
            "", "Snooze", " ", "—", "snooze", "Snooze.", "Denver Biscuit Co", "Denver Biscuit Co."]}]}
        b = Brand("x", {"name": "Cafe Brazil", "website": "https://example.org", "city": "Denver",
                        "geo_queries": ["best brunch in Denver?"]})
        r = geo.ask_assistants(b)
    finally:
        geo.active_platforms, llm_mod.structured = orig
    assert r[0]["mentioned"] is False
    assert r[0]["businesses"] == ["Snooze", "Denver Biscuit Co"]


def test_named_instead_list_needs_the_whole_name_in_the_answer():
    """The "who AI named instead" list keeps only names really written in the answer. The check was a
    plain substring test, so a name the extraction got wrong ("Ace", "Art Cafe") passed when its letters
    sat inside other words ("a great place", "Smart Cafe"), and the report listed a business AI never
    named. Names now have to appear as whole words."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand
    import marketing_ai.llm as llm_mod

    answer = "Smart Cafe is a great place for brunch. Joe's Diner is good too."
    orig = (geo.active_platforms, llm_mod.structured)
    try:
        geo.active_platforms = lambda: {geo.CORE_PLATFORM: lambda q: (answer, [])}
        llm_mod.structured = lambda *a, **k: {"answers": [{"index": 0, "businesses_named": [
            "Ace", "Art Cafe", "Smart Cafe", "Joe's Diner"]}]}
        b = Brand("x", {"name": "Cafe Brazil", "website": "https://example.org", "city": "Denver",
                        "geo_queries": ["best brunch in Denver?"]})
        r = geo.ask_assistants(b)
    finally:
        geo.active_platforms, llm_mod.structured = orig
    assert r[0]["businesses"] == ["Smart Cafe", "Joe's Diner"]

def test_fixes_for_an_online_business_skip_where_and_area_you_serve():
    # A shop with no city (it sells online) shouldn't be told to say "where" or "the area you serve".
    audit = {**AUDIT, "h1": [], "word_count": 50}
    local = {f["key"]: f["how"] for f in free_check.fixes({**FORM, "audit": audit}, 99)}
    online = {f["key"]: f["how"] for f in free_check.fixes({**FORM, "city": "", "audit": audit}, 99)}
    for key in ("Title and meta", "Clear H1", "Enough text"):
        assert key in local and key in online, key
        assert "who it's for" in online[key], key
        assert " where" not in online[key] and "area you serve" not in online[key], key
    assert "what you do and where" in local["Clear H1"] and "area you serve" in local["Enough text"]
    assert local.keys() == online.keys()


def test_schema_and_llms_fixes_for_an_online_business_skip_address_hours_and_where_you_work():
    # An online shop has no street address or opening hours, and no "where you work".
    audit = {**AUDIT, "schema_types": [], "llms_txt_found": False}
    local = {f["key"]: f["how"] for f in free_check.fixes({**FORM, "audit": audit}, 99)}
    online = {f["key"]: f["how"] for f in free_check.fixes({**FORM, "city": "", "audit": audit}, 99)}
    for key in ("Business schema", "llms.txt"):
        assert key in local and key in online, key
        for word in ("address, phone", "hours", "where you work"):
            assert word not in online[key], (key, word)
    assert "address, phone number and hours" in local["Business schema"]
    assert "where you work" in local["llms.txt"]
    assert "who it's for" in online["llms.txt"]


def test_empty_duplicate_meta_description_does_not_erase_the_real_one():
    # Some sites print the description twice, a real one from an SEO plugin and an empty one from
    # the theme (or the other way round). The empty tag used to overwrite the real one, so the free
    # check said "meta 0 chars" and told the owner to write a description they already have.
    real = "Family owned AC and heating repair in Fort Worth since 1998. Same day service."
    for html in (f'<head><meta name="description" content="{real}"><meta name="description" content=""></head>',
                 f'<head><meta name="description" content=""><meta name="description" content="{real}"></head>',
                 f'<head><meta name="description" content="{real}"><meta name="description"></head>'):
        p = site_audit._PageParser()
        p.feed(html)
        assert p.meta["description"] == real
    # A page with only an empty description still has none
    p = site_audit._PageParser()
    p.feed('<head><meta name="description" content="  "></head>')
    assert p.meta["description"] == ""


def test_json_ld_read_when_script_type_has_capitals_or_spaces():
    """MIME types match in any letter case, and browsers strip spaces around a script's type.
    A theme writing type="application/LD+JSON" or type=" application/ld+json " was read as an
    ordinary script, so its schema was skipped and the site lost the 8 "Business schema" points."""
    for t in ("application/LD+JSON", " application/ld+json ", "Application/Ld+Json"):
        p = site_audit._PageParser()
        p.feed(f"<script type='{t}'>{{\"@type\": \"Dentist\"}}</script>")
        assert site_audit._page_schema_types(p) == ["Dentist"], t
    # Ordinary scripts are still not read as schema
    p = site_audit._PageParser()
    p.feed("<script type='text/javascript'>var x = {\"@type\": \"Dentist\"};</script><script>1</script>")
    assert site_audit._page_schema_types(p) == []


def test_canonical_link_found_when_rel_has_capitals_or_more_words():
    """rel is a list of words matched in any letter case (HTML standard), so rel="Canonical" and
    rel=" canonical " are canonical links. Before, only rel="canonical" exactly counted, so the audit
    said "canonical": "" and the SEO audit could tell a customer to add a tag their site already has."""
    for rel in ("Canonical", " canonical ", "CANONICAL", "canonical alternate"):
        p = site_audit._PageParser()
        p.feed(f'<head><link rel="{rel}" href="https://joesac.com/"></head>')
        assert p.meta.get("canonical") == "https://joesac.com/", rel
    # Other link types are not canonical
    p = site_audit._PageParser()
    p.feed('<head><link rel="stylesheet" href="/s.css"><link rel="noncanonical" href="/x"><link rel="icon" href="/i.png"></head>')
    assert "canonical" not in p.meta


def test_crawl_reads_each_page_once(monkeypatch):
    """The onboarding crawl reads up to 8 pages for the facts drafts quote. It kept each link as
    written, so the homepage linked as https://www.joesac.com/ was read again as another page, and
    one About page linked as /about, https://www.joesac.com/about and http://joesac.com/about took
    three of the 8 slots. Pages like Services and Contact were then never read."""
    links = ["/", "https://www.joesac.com/", "http://joesac.com", "/#services", "/about", "/about/",
             "https://www.joesac.com/about", "http://joesac.com/about", "https://WWW.JoesAC.com/about#team",
             "/services", "/contact", "/reviews", "/areas", "/team", "/specials", "/blog", "/careers"]
    home = "<html><body>" + "".join(f'<a href="{l}">x</a>' for l in links) + "</body></html>"
    fetched = []

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        fetched.append(url)
        return 200, "<html><body>Page</body></html>" if fetched[1:] else home

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    paths = [urlparse(u).path.rstrip("/") for u in crawled]
    assert paths.count("") == 1  # the homepage once
    assert paths.count("/about") == 1
    assert len(crawled) == 8 and len(set(paths)) == 8
    assert "/services" in paths and "/contact" in paths


def test_index_file_links_are_the_homepage(monkeypatch):
    """Older sites link "Home" to index.html or index.php. That is the homepage, not another page.
    Before, the audit counted it as an internal page and the onboarding crawl read the homepage a
    second time, using up one of its 8 page slots. /blog/index.html is the /blog page."""
    links = ["index.html", "/index.php", "/Index.HTM", "/default.aspx", "/about", "/blog/index.html", "/blog/",
             "/index-of-services", "/services/index.html?x=1"]
    home = "<html><body>" + "".join(f'<a href="{l}">x</a>' for l in links) + "</body></html>"
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, home) if url == "https://joesac.com" else (404, ""))
    a = site_audit.audit("joesac.com")
    assert a["internal_links"] == 4  # /about, /blog, /index-of-services, /services?x=1

    fetched = []

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        fetched.append(url)
        return 200, "<html><body>Page</body></html>" if fetched[1:] else home

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    paths = [urlparse(p["url"]).path for p in site_audit.crawl("joesac.com")]
    assert not set(paths) & {"/index.html", "/index.php", "/Index.HTM", "/default.aspx"}  # homepage read once
    assert sum(1 for p in paths if p.startswith("/blog")) == 1
    assert len(paths) == 5  # homepage, /about, /blog, /index-of-services, /services?x=1


def test_summary_lists_each_other_business_once_across_answers():
    # Each answer is deduped on its own, but the three answers can write the same business
    # differently ("Joe’s AC" with a curly apostrophe in one, "Joe's AC" or "joe's ac." in another).
    # The report's "who AI named instead" list should show it once, as first written.
    r = {"result": {"answers": [
        {"query": "q1", "mentioned": False, "businesses": ["Joe’s AC", "Cool Air"]},
        {"query": "q2", "mentioned": False, "businesses": ["Joe's AC", "COOL AIR."]},
        {"query": "q3", "mentioned": True, "businesses": ["joe's ac", "Polar Bear HVAC"]},
    ]}}
    s = free_check.summary(r)
    assert s["others"] == ["Joe’s AC", "Cool Air", "Polar Bear HVAC"]
    assert s["asked"] == 3 and s["hits"] == 1


def test_report_with_no_fixes_only_says_local_directories_to_a_local_business(env, monkeypatch):
    # A site with nothing to fix gets one next step. "Local directories" reads wrong to an online shop
    # or software company that left the city blank, so they are pointed at directories in their field.
    monkeypatch.setattr(free_check, "fixes", lambda r, limit=3: [])
    c = env["c"]
    local = start(c)
    c.post(local, data={"email": "x@y.com"})
    page = c.get(local).get_data(as_text=True)
    assert "has the basics AI tools look for" in page and "review sites and local directories" in page

    online = start(c, ip="2.2.2.2", city="", business_type="candle shop")
    c.post(online, data={"email": "a@b.com"})
    page = c.get(online).get_data(as_text=True)
    assert "has the basics AI tools look for" in page and "local directories" not in page
    assert "review sites and directories in your field" in page


def test_json_ld_types_written_as_full_schema_org_addresses(monkeypatch):
    """JSON-LD may name a type by its full address ("@type": "https://schema.org/FAQPage"), which
    schema.org and Google read the same as "FAQPage". The FAQ page check only matched the short name,
    so an FAQ page marked up that way got faq_schema False, and the same type from JSON-LD and
    microdata was listed twice."""
    home = ("<html><head><title>Smile Dental | Denver Dentist</title></head><body>"
            "<script type='application/ld+json'>{\"@context\": \"https://schema.org\", "
            "\"@type\": \"http://schema.org/Dentist\"}</script>"
            "<div itemscope itemtype='https://schema.org/Dentist'></div>"
            "<a href='/faq'>FAQ</a></body></html>")
    faq = ("<html><body><script type='application/ld+json'>{\"@context\": \"https://schema.org\", "
           "\"@type\": \"https://www.schema.org/FAQPage/\"}</script><div id='app'></div></body></html>")
    pages = {"https://smiledental.com": home, "https://smiledental.com/faq": faq}
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("smiledental.com")
    assert a["schema_types"] == ["Dentist"]
    assert a["faq_page"]["faq_schema"] is True

    # Types from other vocabularies and plain names are kept as written
    assert site_audit._schema_types(['{"@type": ["Plumber", "https://example.org/Thing"]}']) == \
        ["Plumber", "https://example.org/Thing"]


def test_empty_sitemap_or_llms_txt_does_not_count_as_found(monkeypatch):
    """Some hosts answer a missing file with status 200 and an empty body, and a site can have an
    empty placeholder llms.txt. A file with nothing in it was counted as found, so the free check
    gave the Sitemap and llms.txt points and said "found" for files that tell AI nothing. An empty
    robots.txt is still found (it's valid and lets every crawler in)."""
    from marketing_ai import site_audit
    home = "<!DOCTYPE html><html><head><title>Joe's AC</title></head><body>Hi</body></html>"
    pages = {"https://joesac.com": home, "https://joesac.com/robots.txt": "",
             "https://joesac.com/sitemap.xml": "", "https://joesac.com/llms.txt": " \n﻿\n"}
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("joesac.com")
    assert (a["robots_txt_found"], a["sitemap_found"], a["llms_txt_found"]) == (True, False, False)
    assert a["ai_crawlers_blocked"] == []

    # An empty sitemap at /sitemap.xml still lets the one listed in robots.txt count
    pages["https://joesac.com/robots.txt"] = "Sitemap: https://joesac.com/sitemap_index.xml\n"
    pages["https://joesac.com/sitemap_index.xml"] = "<?xml version='1.0'?><sitemapindex></sitemapindex>"
    assert site_audit.audit("joesac.com")["sitemap_found"] is True


def test_bad_report_link_shows_friendly_404(env):
    r = env["c"].get("/free-check/doesnotexist")
    html = r.get_data(as_text=True)
    assert r.status_code == 404
    assert 'href="/free-check"' in html and "Run a new free check" in html
    assert "requested URL was not found" not in html


def test_api_404_stays_plain(env):
    r = env["c"].get("/api/growth/status", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 404 and "Run a new free check" not in r.get_data(as_text=True)


def test_email_typed_in_website_box_is_refused_with_a_plain_hint(env):
    # "jane@gmail.com" became https://jane@gmail.com, so the audit ran on gmail.com and the report
    # showed Gmail's site as theirs.
    for bad in ["jane@gmail.com", "mailto:jane@joesac.com", "https://jane@joesac.com", "Jane@JoesAC.com/"]:
        _, err = free_check.clean_inputs({"url": bad, "business_name": "Joe's AC", "city": "", "business_type": "AC repair"})
        assert "email address" in err, bad
    # A page path with "@" is still a website.
    v, err = free_check.clean_inputs({"url": "medium.com/@joesac", "business_name": "Joe's AC", "city": "",
                                      "business_type": "AC repair"})
    assert err == "" and v["url"] == "https://medium.com/@joesac"
    r = env["c"].post("/free-check", data={**FORM, "url": "jane@gmail.com"})
    assert r.status_code == 400 and b"looks like an email address" in r.data and env["audited"] == []


def test_pipes_semicolons_percent_and_stars_are_accepted():
    # People paste a name the way their page title shows it ("Joe's AC | Heating & Cooling"), and
    # write the trade with a % or ; ("100% organic bakery", "Grooming; boarding"). These are not markup
    # or formula characters, and Brand.names() already splits a name on " | ", but the form refused them
    # with "Please keep the business name to plain words".
    v, err = free_check.clean_inputs({"url": "joesac.com", "business_name": "Joe's AC | Heating & Cooling",
                                      "city": "Denver", "business_type": "100% organic bakery"})
    assert err == ""
    assert v["business_name"] == "Joe's AC | Heating & Cooling"
    assert free_check.questions("Denver", v["business_type"])[0] == "What's the best 100% organic bakery in Denver?"
    for name, kind in [("Paws*Claws", "Grooming; boarding"), ("Studio 9", "Hair | nails")]:
        _, err = free_check.clean_inputs({"url": "a.com", "business_name": name, "city": "", "business_type": kind})
        assert err == "", (name, kind)
    # "Joe's AC | Heating & Cooling" still counts as named when AI writes only "Joe's AC".
    brand = Brand("x", {"name": "Joe's AC | Heating & Cooling", "website": ""})
    assert geo._mentioned(brand, "Call Joe's AC for a tune-up.", [])
    # Markup and spreadsheet formula characters are still refused.
    for bad in ["Joe<b>", "=SUM(A1)", "joe@pizza", "Joe`s {AC}"]:
        _, err = free_check.clean_inputs({"url": "a.com", "business_name": bad,
                                          "city": "Denver", "business_type": "pizza shop"})
        assert "business name" in err, bad


def test_trailing_punctuation_after_the_city_is_dropped():
    # "Denver." used to make the questions read "What's the best plumber in Denver.?".
    for typed, want in (("Denver.", "Denver"), ("Austin, TX,", "Austin, TX"), ("Boise!", "Boise"),
                        ("St. Louis.", "St. Louis"), ("Washington D.C.", "Washington D.C."), ("Denver", "Denver")):
        v, err = free_check.clean_inputs({"url": "joesac.com", "business_name": "Joe's AC",
                                          "city": typed, "business_type": "plumber"})
        assert err == "" and v["city"] == want, typed
    assert free_check.questions(v["city"], "plumber")[0] == "What's the best plumber in Denver?"


def test_punctuation_and_wrapping_around_the_website_is_dropped(env):
    # "joesac.com," or "joesac.com." (a phone adds "." after a double space) or a pasted "<joesac.com>"
    # became https://joesac.com, and the audit failed, so the visitor got "We couldn't open that website".
    for typed, want in (("joesac.com,", "https://joesac.com"), ("joesac.com.", "https://joesac.com"),
                        ("www.joesac.com!", "https://www.joesac.com"), ("<joesac.com>", "https://joesac.com"),
                        ('"joesac.com"', "https://joesac.com"), ("(joesac.com).", "https://joesac.com"),
                        ("'https://joesac.com/'", "https://joesac.com/"), ("joesac.com/about.", "https://joesac.com/about"),
                        ("joesac.com", "https://joesac.com"), ("joesac.com/?a=1", "https://joesac.com/?a=1")):
        v, err = free_check.clean_inputs({"url": typed, "business_name": "Joe's AC", "city": "",
                                          "business_type": "AC repair"})
        assert err == "" and v["url"] == want, typed
    # Nothing left but punctuation is still not a website.
    _, err = free_check.clean_inputs({"url": "...", "business_name": "Joe's AC", "city": "", "business_type": "AC"})
    assert "doesn't look right" in err
    env["c"].post("/free-check", data={**FORM, "url": "joesac.com,"})
    assert env["audited"] and env["audited"][-1] == "https://joesac.com"


def test_no_place_words_with_punctuation_or_dashes_still_mean_no_city():
    # "Online!", "Nationwide," or "online-only" were kept as a city, so every AI question read
    # "What's the best olive oil shop in Online?" and the fixes talked about "the area you serve".
    for typed in ("Online!", "Nationwide,", "USA!", "online-only", "Online only.", "Worldwide;", "N/A."):
        v, err = free_check.clean_inputs({**FORM, "city": typed})
        assert err == "" and v["city"] == "", typed
    v, err = free_check.clean_inputs({**FORM, "city": "Online!"})
    assert free_check.questions(v["city"], "olive oil shop")[0] == "What's the best olive oil shop?"
    # Real places are untouched.
    for typed, want in (("Onley, VA", "Onley, VA"), ("Wilkes-Barre", "Wilkes-Barre"), ("U.S. Virgin Islands", "U.S. Virgin Islands")):
        v, err = free_check.clean_inputs({**FORM, "city": typed})
        assert err == "" and v["city"] == want, typed


def test_mistyped_https_in_the_website_is_repaired(env):
    # "https//joesac.com" (colon missed on a phone), "https:/", "https:", "https;//" and "http:///" each got
    # a second https:// in front, so the host read "https" and the visitor was told "We couldn't open that website".
    for typed, want in (("https//joesac.com", "https://joesac.com"), ("https:/joesac.com", "https://joesac.com"),
                        ("https:joesac.com", "https://joesac.com"), ("Https;//joesac.com", "https://joesac.com"),
                        ("http:///joesac.com", "http://joesac.com"), ("HTTP//www.joesac.com/about", "http://www.joesac.com/about"),
                        ("https://joesac.com", "https://joesac.com"), ("Https://joesac.com", "https://joesac.com"),
                        ("http://joesac.com", "http://joesac.com"),
                        # A site whose name starts with "http" or "https" keeps its name.
                        ("httpster.com", "https://httpster.com"), ("https.com", "https://https.com")):
        v, err = free_check.clean_inputs({"url": typed, "business_name": "Joe's AC", "city": "",
                                          "business_type": "AC repair"})
        assert err == "" and v["url"] == want, typed
    env["c"].post("/free-check", data={**FORM, "url": "https//joesac.com"})
    assert env["audited"] and env["audited"][-1] == "https://joesac.com"


def test_faq_heading_after_the_first_15_h2s_still_counts(monkeypatch):
    """The audit keeps only the first 15 h2 headings, and FAQs usually sit near the bottom of a long
    homepage. Page builders put every section and card title in an h2 and FAQ questions in accordion
    divs (not headings), so the "Frequently Asked Questions" h2 was cut off and the free check told
    the owner to add an FAQ they already have."""
    sections = "".join(f"<h2>Section {i}</h2><p>Text.</p>" for i in range(20))
    accordion = "".join(f'<div class="tab-title" role="button">Question {i}</div><div>Answer.</div>' for i in range(4))
    html = f"<html><head><title>Joe's AC</title></head><body><h1>Joe's AC</h1>{sections}" \
           f"<h2>Frequently Asked Questions</h2>{accordion}<h2>Contact us</h2></body></html>"
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, html) if url == "https://joesac.com" else (404, ""))
    a = site_audit.audit("joesac.com")
    assert len(a["h2"]) <= 18  # still short for agent prompts
    assert a["h2"][:15] == [f"Section {i}" for i in range(15)]
    assert "Frequently Asked Questions" in a["h2"] and "Contact us" not in a["h2"]
    s = geo.score(free_check._brand(FORM), a, [])
    assert next(x["points"] for x in s["groups"]["Content readiness"]["signals"] if x["label"] == "FAQ content") == 7


def test_faq_page_counted_for_its_markup_does_not_say_zero_questions():
    """An FAQ page with FAQPage markup counts even when its questions sit in plain divs we don't read.
    The customer home screen showed a check mark next to "0 questions on /faq" (and "1 questions"),
    which reads as a contradiction. Now it says what was found: the markup."""
    brand = free_check._brand({"business_name": "Smile Dental", "url": "smiledental.com", "city": "Denver",
                               "business_type": "dentist"})

    def faq_signal(faq_page):
        s = geo.score(brand, {**AUDIT, "h2": [], "homepage_questions": 0, "schema_types": [], "faq_page": faq_page}, [])
        return next(x for x in s["groups"]["Content readiness"]["signals"] if x["label"] == "FAQ content")

    zero = faq_signal({"url": "https://smiledental.com/faq", "found": True, "questions": 0, "faq_schema": True})
    assert zero["points"] == 7 and zero["measured"] == "FAQ markup on /faq"
    one = faq_signal({"url": "https://smiledental.com/faq", "found": True, "questions": 1, "faq_schema": True})
    assert one["points"] == 7 and one["measured"] == "FAQ markup on /faq, 1 question read"
    many = faq_signal({"url": "https://smiledental.com/faq", "found": True, "questions": 4, "faq_schema": True})
    assert many["points"] == 7 and many["measured"] == "4 questions on /faq"
    none = faq_signal({"url": "https://smiledental.com/faq", "found": True, "questions": 1, "faq_schema": False})
    assert none["points"] == 0 and none["measured"] == "/faq linked but no questions found on it"


def test_business_schema_inside_website_or_page_node_counts():
    """A business written inside a WebSite's publisher or a page's about or mainEntity is valid
    schema.org. Before, only the outer type was read, so the owner lost the Business schema points and
    was told to add business details they already have."""
    nested = ('{"@context": "https://schema.org", "@type": "WebSite", "name": "Smile Dental",'
              ' "publisher": {"@type": "Dentist", "name": "Smile Dental"}}')
    assert site_audit._schema_types([nested]) == ["WebSite", "Dentist"]
    page = '{"@graph": [{"@type": "WebPage", "about": [{"@type": ["Plumber"]}], "mainEntity": {"@type": "https://schema.org/Bakery"}}]}'
    assert site_audit._schema_types([page]) == ["WebPage", "Plumber", "Bakery"]
    assert site_audit._schema_types(['{"@type": "AboutPage", "mainEntity": {"@type": "Organization"}}']) == \
        ["AboutPage", "Organization"]
    # Another company inside an article or product is not the site's business.
    assert site_audit._schema_types(['{"@type": "Article", "publisher": {"@type": "NewsMediaOrganization"}}']) == ["Article"]
    assert site_audit._schema_types(['{"@type": "Product", "brand": {"@type": "Organization"}}']) == ["Product"]
    # Odd values never crash.
    assert site_audit._schema_types(['{"@type": "WebSite", "publisher": "Smile Dental", "about": [null, 3]}']) == ["WebSite"]
    assert site_audit._schema_types(['{"@type": 5, "publisher": {"@type": "Dentist"}}']) == [5]

    brand = free_check._brand({"business_name": "Smile Dental", "url": "smiledental.com", "city": "Denver",
                               "business_type": "dentist"})
    s = geo.score(brand, {**AUDIT, "schema_types": site_audit._schema_types([nested])}, [])
    sig = next(x for x in s["groups"]["Technical setup"]["signals"] if x["label"].startswith("Business schema"))
    assert sig["points"] == sig["max"]


def test_mention_found_when_ai_drops_a_leading_the():
    """Owners type "The Swiss Clock LLC" or "The Pickle Jar", and AI answers often write "Swiss Clock"
    or "Pickle Jar". The report said "not named" and listed their own business under "Instead it named".
    A one-word leftover ("The Kitchen") and a leftover that names the town ("The Denver Dentist") don't
    count, so they can't match ordinary words in an answer."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "https://example.org", "city": "Denver, CO"}),
                              answer, [])

    assert hit("The Swiss Clock LLC", "Try Swiss Clock on O Street.")
    assert hit("The Pickle Jar", "Pickle Jar has great sandwiches.")
    assert hit("the smith & sons co", "Smith and Sons Co is well rated.")
    assert hit("The Pickle Jar", "The Pickle Jar has great sandwiches.")
    assert not hit("The Kitchen", "Any kitchen remodeler can help.")
    assert not hit("The Denver Dentist", "Ask a Denver dentist about whitening.")
    assert not hit("Theory Coffee", "Coffee is good here.")


def test_crawl_priority_pages_when_site_name_holds_a_priority_word(monkeypatch):
    """The crawl reads About, FAQ, Contact and similar pages first. It looked for those words in the
    whole address, so for abcservices.com every link held "service", nothing was put first, and a
    homepage with many gallery or blog links filled the 8 pages before About, FAQ and Contact."""
    links = [f"/gallery/{i}" for i in range(10)] + ["/about", "/faq", "/contact"]
    home = "<html><body>" + "".join(f'<a href="{l}">x</a>' for l in links) + "</body></html>"
    fetched = []

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        fetched.append(url)
        return 200, "<html><body>Page</body></html>" if fetched[1:] else home

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    paths = [urlparse(p["url"]).path for p in site_audit.crawl("abcservices.com")]
    assert len(paths) == 8
    assert "/about" in paths and "/faq" in paths and "/contact" in paths


def test_signup_page_has_search_and_share_tags(env, monkeypatch):
    # /signup is crawlable (robots.txt allows it) but had no description, canonical or share picture.
    monkeypatch.setattr(config, "PUBLIC_URL", "https://app.ravenmarkx.com")
    html = env["c"].get("/signup?email=a@b.com").get_data(as_text=True)
    assert '<meta name="description" content="Create your Ravenmark account and start a 7-day free trial.' in html
    assert '<link rel="canonical" href="https://app.ravenmarkx.com/signup">' in html
    assert '<meta property="og:url" content="https://app.ravenmarkx.com/signup">' in html
    assert '<meta property="og:title" content="Create your Ravenmark account">' in html
    assert '<meta property="og:image" content="https://app.ravenmarkx.com/static/share.png">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html
    # Sign-in and password reset pages stay without share tags
    for path in ("/login", "/forgot"):
        other = env["c"].get(path).get_data(as_text=True)
        assert "og:image" not in other and 'rel="canonical"' not in other
    # The free check still uses the same public address
    assert '<link rel="canonical" href="https://app.ravenmarkx.com/free-check">' in env["c"].get("/free-check").get_data(as_text=True)


def test_report_says_its_fixes_are_the_biggest_when_more_were_found(env, monkeypatch):
    """The email step says "We found 6 things", then the report listed only "3 quick fixes" with no word on
    the other 3. The report now says these are the biggest and how many were found in all."""
    c = env["c"]
    page_url = start(c)
    r = free_check.get(page_url.rsplit("/", 1)[1])
    total = free_check.fix_count(r)
    assert total > 3  # the test site is missing a sitemap, llms.txt, schema, a search summary and more
    gate = c.get(page_url).get_data(as_text=True)
    assert f"We found <b>{total} things</b>" in gate
    c.post(page_url, data={"email": "x@y.com"})
    page = c.get(page_url).get_data(as_text=True)
    assert "The 3 biggest fixes for your website" in page and "3 quick fixes" not in page
    assert f"We found {total} things in all. Start with these 3." in page

    # Three or fewer found: every one is shown, so the heading stays as it was and no extra line
    few = [{"key": "Sitemap", "title": "Add a list of your pages", "how": "x", "lost": 5},
           {"key": "llms.txt", "title": "Add a short summary written for AI", "how": "y", "lost": 3}]
    monkeypatch.setattr(free_check, "fixes", lambda r, limit=3: few[:limit])
    other = start(c, ip="2.2.2.2")
    c.post(other, data={"email": "a@b.com"})
    page = c.get(other).get_data(as_text=True)
    assert "2 quick fixes for your website" in page and "biggest fixes" not in page and "in all" not in page


def test_shared_host_website_is_not_a_mention_by_itself():
    """Small businesses often enter their Facebook page, Google Site or Linktree as their website. The
    bare host (facebook.com) was added as one of their names, so any AI answer that cited Facebook for
    another business read as "AI named you". The page path is what identifies them on a shared host."""
    brand = Brand("x", {"name": "Joes Bakery", "website": "https://www.facebook.com/joesbakery/", "city": "Denver"})
    assert "facebook.com" not in brand.names()
    assert not geo._mentioned(brand, "Rosie Cakes posts specials on facebook.com.",
                              ["https://www.facebook.com/rosiecakes"])
    assert geo._mentioned(brand, "Try these.", ["https://www.facebook.com/joesbakery"])
    assert geo._mentioned(brand, "Try these.", ["https://m.facebook.com/joesbakery?ref=x"])
    for site in ("https://sites.google.com/view/joes", "linktr.ee/joes", "https://www.instagram.com/joes",
                 "https://www.yelp.com/biz/joes-bakery-denver", "https://www.etsy.com/shop/joes"):
        b = Brand("x", {"name": "Joes Bakery", "website": site})
        assert not geo._mentioned(b, "Others.", ["https://sites.google.com/view/other", "https://linktr.ee/other",
                                                 "https://instagram.com/other", "https://www.yelp.com/biz/other",
                                                 "https://www.etsy.com/shop/other"]), site
    # A shared host with no page path adds nothing, and a business's own domain still counts.
    assert Brand("x", {"name": "Joes Bakery", "website": "facebook.com"}).names() == ["Joes Bakery"]
    assert "joesbakery.com" in Brand("x", {"name": "Joes Bakery", "website": "https://joesbakery.com/"}).names()


def test_questions_add_service_when_the_trade_is_typed_as_the_work():
    # "Plumbing" read "Can you recommend a good plumbing near Denver?" in the report and to AI.
    assert free_check.questions("Denver", "Plumbing")[1] == "Can you recommend a good plumbing service near Denver?"
    assert free_check.questions("Denver", "Pet grooming")[0] == "What's the best pet grooming service in Denver?"
    assert free_check.questions("", "Accounting")[2] == "Which accounting service has the best reviews?"
    assert free_check.questions("Denver", "Plumbing in Denver")[0] == "What's the best plumbing service in Denver?"
    assert free_check.questions("Denver", "Plumbing and heating")[0] == "What's the best plumbing and heating service in Denver?"
    # Nouns that already name the business, plurals and -ing things are left alone
    assert free_check.questions("Denver", "Roofing company")[0] == "What's the best roofing company in Denver?"
    assert free_check.questions("Denver", "Bookkeeping services")[0] == "What are the best bookkeeping services in Denver?"
    assert free_check.questions("Denver", "Clothing")[0] == "What's the best clothing in Denver?"
    assert free_check.questions("Denver", "Bowling alley")[0] == "What's the best bowling alley in Denver?"


def test_mention_found_when_ai_writes_co_for_company_or_the_other_way():
    """Owners type "Tarpon Sponge Company" or "Joe's Coffee Co.", and AI answers often write the other
    form ("Tarpon Sponge Co.", "Joe's Coffee Company"). The report said "not named" and listed their own
    business under "Instead it named". Only when two words come before it, so a generic "Coffee Co."
can't match every "coffee company" in an answer."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "https://example.org", "city": "Denver, CO"}),
                              answer, [])

    assert hit("Tarpon Sponge Company", "Tarpon Sponge Co. on the docks sells natural sponges.")
    assert hit("Joe's Coffee Co.", "Joe's Coffee Company roasts in house.")
    assert hit("Joe's Coffee Co", "Joe's Coffee Company roasts in house.")
    assert hit("Acme Supply Co., Inc.", "Acme Supply Company has it in stock.")
    assert hit("Smith & Sons Co.", "Smith and Sons Company does roofs.")
    # Plain matches still work, and other businesses still don't count
    assert hit("Tarpon Sponge Company", "Tarpon Sponge Company on the docks.")
    assert not hit("Tarpon Sponge Company", "Sponge Co. sells sponges.")
    assert not hit("Coffee Co.", "Any coffee company near you.")
    assert not hit("Denver Coffee Co.", "The best Denver coffee company is Ace.")
    assert not hit("Joe's Coffee Co.", "Jim's Coffee Company roasts in house.")


def test_real_faq_page_wins_over_a_blog_post_with_questions_in_its_address(monkeypatch):
    """The first link with "faq" or "questions" in its path was read as the FAQ page. A blog post
    teaser like /blog/5-questions-to-ask-your-dentist above the real /faq link took its place, so
    the owner was told their FAQ page had no questions."""
    home = ("<html><head><title>Smile Dental in Denver</title></head><body>"
            "<a href='/blog/5-questions-to-ask-your-dentist/'>Read</a><a href='/about'>About</a>"
            "<a href='/faq/'>FAQ</a></body></html>")
    faq = "<html><body>" + "".join(f"<h3>Question {i}?</h3>" for i in range(4)) + "</body></html>"
    blog = "<html><body><h1>5 questions to ask your dentist</h1><p>Some text.</p></body></html>"
    pages = {"https://smiledental.com": home, "https://smiledental.com/faq/": faq,
             "https://smiledental.com/blog/5-questions-to-ask-your-dentist/": blog}
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("smiledental.com")
    assert a["faq_page"]["url"] == "https://smiledental.com/faq/" and a["faq_page"]["questions"] == 4


def test_faq_link_picks_page_names_and_falls_back_to_the_first_match():
    pick = site_audit._faq_link
    base = "https://joesac.com"
    assert pick(base, ["/blog/questions-about-ac", "/help/frequently-asked-questions.html"]) \
        == "https://joesac.com/help/frequently-asked-questions.html"
    assert pick(base, ["/blog/10-ac-questions", "/pages/FAQs"]) == "https://joesac.com/pages/FAQs"
    assert pick(base, ["/blog/10-ac-questions", "/faq-page/"]) == "https://joesac.com/faq-page/"
    assert pick(base, ["/blog/questions-about-ac", "/support/questions-and-answers"]) \
        == "https://joesac.com/blog/questions-about-ac"  # no page named for its FAQ, first one stays
    assert pick(base, ["/faq.pdf", "https://other.com/faq", "/about"]) is None


def test_town_with_its_state_in_the_name_is_not_a_name():
    """A name typed "Joe's Pizza - Fort Worth TX" with the city "Fort Worth, TX" added "Fort Worth TX" as a
    way of writing the business, so any AI answer naming another pizza place "in Fort Worth, TX" counted as
    recommending Joe's. A part that is only a state ("Hill Country BBQ - Texas") did the same for every
    answer that said Texas."""
    answer = "Try Mario's Pizza in Fort Worth, TX, or any spot in Fort Worth, Texas."
    for name, city in [("Joe's Pizza - Fort Worth TX", "Fort Worth, TX"),
                       ("Joe's Pizza (Fort Worth, Texas)", "Fort Worth"),
                       ("Joe's Pizza | Fort Worth TX", "Fort Worth"),
                       ("Joe's Pizza - Texas", ""),
                       ("Joe's Pizza - New York, NY", "New York")]:
        brand = Brand("x", {"name": name, "city": city, "website": ""})
        assert "Joe's Pizza" in brand.names(), name
        assert not geo._mentioned(brand, answer + " Also New York, NY.", []), (name, brand.names())
        assert geo._mentioned(brand, "Joe's Pizza is a local favorite.", []), name
    # A real second name is still kept, and a part that only starts with the town is not dropped.
    brand = Brand("x", {"name": "Neeley AI Leadership Club - N.A.I.L.", "city": "Fort Worth, TX", "website": ""})
    assert "N.A.I.L." in brand.names()
    brand = Brand("x", {"name": "Joe's Pizza - Fort Worth Stockyards", "city": "Fort Worth", "website": ""})
    assert "Fort Worth Stockyards" in brand.names()


def test_letter_number_names_match_with_or_without_a_dash():
    # "A1 Plumbing" typed by the owner used to read as not named when AI wrote "A-1 Plumbing", and the other way.
    for name, answer in [("A1 Plumbing", "Call A-1 Plumbing for leaks."), ("A-1 Plumbing", "A1 Plumbing is quick."),
                         ("K9 Academy", "K\u20139 Academy trains dogs."), ("K-9 Academy", "Try K9 Academy.")]:
        assert geo._mentioned(Brand("x", {"name": name, "website": ""}), answer, []), (name, answer)
    # A different number is still a different business, and other dashes still split words.
    assert not geo._mentioned(Brand("x", {"name": "A-1 Plumbing", "website": ""}), "A-2 Plumbing is quick.", [])
    assert geo._mentioned(Brand("x", {"name": "7-Eleven Auto", "website": ""}), "Try 7 Eleven Auto.", [])


def test_saint_and_mount_match_their_short_forms():
    # "St. Mary Animal Clinic" typed by the owner used to read as not named when AI wrote "Saint Mary Animal
    # Clinic", and "Mt. Vernon Dental" when it wrote "Mount Vernon Dental" (and the other way round).
    for name, answer in [("St. Mary Animal Clinic", "Saint Mary Animal Clinic is kind."),
                         ("Saint Mary Animal Clinic", "Try St Mary Animal Clinic."),
                         ("Mt. Vernon Dental", "Mount Vernon Dental is near."),
                         ("Mount Vernon Dental", "I like Mt. Vernon Dental.")]:
        assert geo._mentioned(Brand("x", {"name": name, "website": ""}), answer, []), (name, answer)
    # Still whole words only, and a different saint or mountain is still a different business.
    assert not geo._mentioned(Brand("x", {"name": "St. Mary Animal Clinic", "website": ""}),
                              "Saint Marys Animal Clinic is kind.", [])
    assert not geo._mentioned(Brand("x", {"name": "Mt. Vernon Dental", "website": ""}),
                              "Mount Hood Dental is near.", [])
    assert not geo._mentioned(Brand("x", {"name": "Stone Dental", "website": ""}), "Saintone Dental", [])


def test_ordinal_digits_match_their_words():
    # "1st Choice Roofing" typed by the owner used to read as not named when AI wrote "First Choice Roofing"
    # (and the other way round). Same for 2nd to 10th.
    for name, answer in [("1st Choice Roofing", "First Choice Roofing fixed it."),
                         ("First Choice Roofing", "Try 1st Choice Roofing."),
                         ("2nd Street Bakery", "Second Street Bakery is good."),
                         ("Third Coast Coffee", "I like 3rd Coast Coffee."),
                         ("5th Avenue Salon", "FIFTH AVENUE SALON is near.")]:
        assert geo._mentioned(Brand("x", {"name": name, "website": ""}), answer, []), (name, answer)
    # A different number is still a different business, and only whole ordinals change.
    assert not geo._mentioned(Brand("x", {"name": "1st Choice Roofing", "website": ""}),
                              "Second Choice Roofing is near.", [])
    assert not geo._mentioned(Brand("x", {"name": "21st Century Dental", "website": ""}),
                              "Twenty First Century Dental", [])
    assert not geo._mentioned(Brand("x", {"name": "First Choice Roofing", "website": ""}),
                              "11st Choice Roofing", [])


def test_hitech_matches_hi_tech():
    # "HiTech Auto Repair" typed by the owner used to read as not named when AI wrote "Hi-Tech Auto Repair"
    # (and the other way round), because the dash split the word in two.
    for name, answer in [("HiTech Auto Repair", "Hi-Tech Auto Repair fixed my car."),
                         ("Hi-Tech Auto Repair", "Try HiTech Auto Repair."),
                         ("Hi Tech Auto Repair", "HI-TECH AUTO REPAIR is near."),
                         ("Hi-Tech Auto Repair", "Hi Tech Auto Repair is near.")]:
        assert geo._mentioned(Brand("x", {"name": name, "website": ""}), answer, []), (name, answer)
    # A different word is still a different business.
    assert not geo._mentioned(Brand("x", {"name": "HiTech Auto Repair", "website": ""}),
                              "High Tech Auto Repair is near.", [])
    assert not geo._mentioned(Brand("x", {"name": "Hi-Tech Auto Repair", "website": ""}),
                              "Tech Auto Repair is near.", [])


def test_mention_found_with_and_for_plus_sign():
    """"Salt + Light Studio" (or "Salt+Light Studio") typed in the form never matched an AI answer
    naming "Salt and Light Studio", so the owner was told AI didn't name them. "&" already worked."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer):
        return geo._mentioned(Brand("x", {"name": name, "website": "", "city": "Denver"}), answer, [])

    assert hit("Salt + Light Studio", "Try Salt and Light Studio downtown.")
    assert hit("Salt+Light Studio", "Try Salt and Light Studio downtown.")
    assert hit("Salt + Light Studio", "Salt & Light Studio is good.")
    assert hit("Salt and Light Studio", "Salt + Light Studio is good.")
    # Only a "+" between two words. "C++ Academy" is left as typed, and a one-word leftover never counts.
    assert "C and and Academy" not in Brand("x", {"name": "C++ Academy", "website": ""}).names()
    assert not hit("Salt + Light Studio", "Light Studio is good.")
    assert not hit("Salt + Light Studio", "Salt and Pepper Studio is good.")


def test_mention_found_with_word_hyphen_joined_or_not():
    """An owner who typed "Tri-County Roofing" was told AI did not name them when the answer wrote
    "TriCounty Roofing", and the other way round, because the hyphen split the word in two."""
    from marketing_ai import geo
    from marketing_ai.brand import Brand

    def hit(name, answer, urls=()):
        return geo._mentioned(Brand("x", {"name": name, "website": "", "city": "Waco"}), answer, list(urls))

    assert hit("Tri-County Roofing", "We like TriCounty Roofing in Waco.")
    assert hit("TriCounty Roofing", "We like Tri-County Roofing in Waco.")
    assert hit("Re-Bath Waco", "ReBath Waco redid our tub.")
    assert hit("Tri\u2010County Roofing", "Tricounty Roofing is good.")  # the Unicode hyphen too
    # As before, a hyphen and a space still match
    assert hit("Tri-County Roofing", "Try Tri County Roofing.")
    assert hit("Tri County Roofing", "Try Tri-County Roofing.")
    # A spaced dash is not a word hyphen, and other businesses still don't match
    assert not hit("Tri-County Roofing", "Try Bi-County Roofing.")
    assert not hit("TriCounty Roofing", "Try Tri - County Plumbing.")
    # "A-1" still reads as one word, and "A-2" still differs
    assert hit("A1 Plumbing", "A-1 Plumbing came fast.")
    assert not hit("A1 Plumbing", "A-2 Plumbing came fast.")


def test_business_names_with_quote_marks_are_accepted():
    # A nickname in quotes is common ('Tacos "El Rey"'), and phones type curly quotes by default
    # ("Hart’s “Best” BBQ"). Both used to get "Please keep the business name to plain words", so the
    # owner couldn't run the free check at all. Curly quotes are stored as plain ones.
    for name, want in [('Tacos "El Rey"', 'Tacos "El Rey"'),
                       ("Hart\u2019s \u201cBest\u201d BBQ", 'Hart\'s "Best" BBQ')]:
        v, err = free_check.clean_inputs({"url": "a.com", "business_name": name,
                                          "city": "Denver", "business_type": "restaurant"})
        assert err == "", name
        assert v["business_name"] == want
    # AI answers drop the quotes, and the business still counts as named.
    assert geo._mentioned(Brand("x", {"name": 'Tacos "El Rey"', "website": ""}), "Try Tacos El Rey on Main.", [])
    # Markup is still refused.
    _, err = free_check.clean_inputs({"url": "a.com", "business_name": '"<b>Joe</b>"',
                                      "city": "Denver", "business_type": "restaurant"})
    assert "business name" in err


def test_crawl_skips_links_that_serve_a_file_without_a_file_ending(monkeypatch):
    # Links like /menu (a PDF) or /photo?id=3 (a JPEG) have no file ending, so the crawl read their
    # bytes as page text, and that garbage went into the facts drafts quote from.
    home = ('<html><body><a href="/menu">Menu</a><a href="/photo?id=3">Photo</a>'
            '<a href="/about">About</a><a href="/contact">Contact</a></body></html>')
    types = {"https://joesac.com/menu": "application/pdf", "https://joesac.com/photo?id=3": "image/jpeg",
             "https://joesac.com/about": "text/html", "https://joesac.com/contact": ""}

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        if url == "https://joesac.com":
            return 200, home
        if kinds is not None:
            kinds.append(types[url])
        return 200, "%PDF-1.4 garbage" if url in types and types[url] not in ("text/html", "") else "<html><body>Real page</body></html>"

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    assert crawled == ["https://joesac.com", "https://joesac.com/about", "https://joesac.com/contact"]


def test_crawl_gives_a_dead_or_file_link_slot_to_the_next_page(monkeypatch):
    # A broken link or a link serving a PDF used up one of the 8 slots, so real pages past it
    # were never read. Now the next link gets the slot, with tries capped at twice the slots.
    links = ["/dead", "/menu"] + [f"/page{i}" for i in range(1, 20)]
    home = "<html><body>" + "".join(f'<a href="{l}">x</a>' for l in links) + "</body></html>"
    fetched = []

    def fake_fetch(url, timeout=15, landed=None, kinds=None):
        fetched.append(url)
        if url == "https://joesac.com":
            return 200, home
        if url.endswith("/dead"):
            return 404, ""
        if kinds is not None:
            kinds.append("application/pdf" if url.endswith("/menu") else "text/html")
        return 200, "<html><body>Real page</body></html>"

    monkeypatch.setattr(site_audit, "_fetch", fake_fetch)
    crawled = [p["url"] for p in site_audit.crawl("joesac.com")]
    assert crawled == ["https://joesac.com"] + [f"https://joesac.com/page{i}" for i in range(1, 8)]
    assert len(fetched) == 1 + 9  # stops once 8 pages are read

    # A site of nothing but dead links stops after twice the slots.
    fetched.clear()
    home = "<html><body>" + "".join(f'<a href="/dead{i}">x</a>' for i in range(30)) + "</body></html>"
    monkeypatch.setattr(site_audit, "_fetch", lambda url, timeout=15, landed=None, kinds=None:
                        (fetched.append(url) or (200, home)) if url == "https://joesac.com" else (fetched.append(url) or (404, "")))
    assert [p["url"] for p in site_audit.crawl("joesac.com")] == ["https://joesac.com"]
    assert len(fetched) == 1 + 14


def test_fetch_reports_the_content_type(monkeypatch):
    class Resp:
        status = 200

        def __init__(self, ctype):
            import email.message
            self.headers = email.message.Message()
            if ctype:
                self.headers["Content-Type"] = ctype

        def geturl(self):
            return "https://joesac.com/menu"

        def read(self, n):
            return b"<html></html>"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    for ctype, want in [("application/PDF; charset=binary", "application/pdf"),
                        ("text/html; charset=utf-8", "text/html"), (None, "")]:
        monkeypatch.setattr(site_audit, "is_public_url", lambda url: True)
        monkeypatch.setattr(site_audit._OPENER, "open", lambda req, timeout=15, c=ctype: Resp(c))
        kinds = []
        assert site_audit._fetch("https://joesac.com/menu", kinds=kinds)[0] == 200
        assert kinds == [want]
        assert site_audit._is_page_type(kinds) == (want != "application/pdf")


def test_questions_add_a_noun_after_yoga_vet_acupuncture_and_dental():
    # Before, "Yoga" asked AI "Can you recommend a good yoga near Denver?".
    assert free_check.questions("Denver", "Yoga")[1] == "Can you recommend a good yoga studio near Denver?"
    assert free_check.questions("Denver", "Hot yoga")[0] == "What's the best hot yoga studio in Denver?"
    assert free_check.questions("", "Yoga")[1] == "Can you recommend a good yoga studio?"
    assert free_check.questions("Boise", "Veterinary")[1] == "Can you recommend a good veterinary clinic near Boise?"
    assert free_check.questions("Boise", "Acupuncture")[0] == "What's the best acupuncture clinic in Boise?"
    assert free_check.questions("Boise", "Pediatric dental")[1] == \
        "Can you recommend a good pediatric dental office near Boise?"
    # Already a full answer, left as typed.
    assert free_check.questions("Denver", "Yoga studio")[1] == "Can you recommend a good yoga studio near Denver?"
    assert free_check.questions("Denver", "Yoga classes")[1] == "Can you recommend good yoga classes near Denver?"
    assert free_check.questions("Boise", "Dental office")[0] == "What's the best dental office in Boise?"
    assert free_check.questions("Boise", "Veterinary hospital")[0] == "What's the best veterinary hospital in Boise?"


def test_long_h1_is_cut_at_a_word_with_dots():
    # The score breakdown cut the homepage heading at 60 characters mid-word ("...adults and senio").
    h1 = "Gentle family dental care in Denver for kids, adults and seniors since 2004"
    s = next(x for x in geo.score(Brand("t", {"name": "T"}), {"h1": [h1]}, [])["groups"]["Content readiness"]["signals"]
             if x["label"] == "Clear H1 heading")
    assert s["measured"] == "Gentle family dental care in Denver for kids, adults and..."
    assert s["points"] == 4
    assert geo._clip("Short heading") == "Short heading"
    assert geo._clip("x" * 80) == "x" * 57 + "..."
    assert len(geo._clip(h1)) <= 60


def test_questions_add_a_noun_after_electrical_and_tattoo():
    # Before, "Electrical" asked AI "What's the best electrical in Boise?" and "Tattoo" "the best tattoo in Boise?".
    assert free_check.questions("Boise", "Electrical")[0] == "What's the best electrical contractor in Boise?"
    assert free_check.questions("Boise", "Plumbing & electrical")[1] == \
        "Can you recommend a good plumbing & electrical contractor near Boise?"
    assert free_check.questions("Boise", "Tattoo")[0] == "What's the best tattoo shop in Boise?"
    assert free_check.questions("Boise", "Tattoo")[2] == "Which tattoo shop in Boise has the best reviews?"
    # An online temporary tattoo brand sells products, so no "shop" without a city.
    assert free_check.questions("", "Temporary tattoo")[0] == "What's the best temporary tattoo?"
    # Already a full answer, left as typed.
    assert free_check.questions("Boise", "Electrical contractor")[0] == "What's the best electrical contractor in Boise?"
    assert free_check.questions("Boise", "Tattoo studio")[0] == "What's the best tattoo studio in Boise?"
    assert free_check.questions("Boise", "Tattoo removal")[0] == "What's the best tattoo removal service in Boise?"
    assert free_check.questions("Boise", "Electrical engineering")[0] == \
        "What's the best electrical engineering service in Boise?"


def test_business_names_with_a_degree_or_dollar_sign_are_accepted():
    # "360° Fitness" and "Ca$h 4 Cars" used to get "Please keep the business name to plain words".
    for name in ["360\u00b0 Fitness", "Ca$h 4 Cars", "$5 Haircuts"]:
        v, err = free_check.clean_inputs({"url": "a.com", "business_name": name,
                                          "city": "Denver", "business_type": "gym"})
        assert err == "", name
        assert v["business_name"] == name
    # AI answers often write the name without the sign, and it still counts as named.
    brand = Brand("x", {"name": "360\u00b0 Fitness", "website": ""})
    assert geo._mentioned(brand, "Try 360 Fitness downtown.", [])
    assert geo._mentioned(brand, "Try 360\u00b0 Fitness downtown.", [])
    # Markup and formula characters are still refused.
    for bad in ["360\u00b0 <b>", "=$A$1", "$5@cuts"]:
        _, err = free_check.clean_inputs({"url": "a.com", "business_name": bad,
                                          "city": "Denver", "business_type": "gym"})
        assert "business name" in err, bad


def test_audit_and_crawl_survive_a_broken_link_on_the_site(monkeypatch):
    # One broken address in a site's own HTML (href="http://[oops", an unclosed bracket) made
    # urlparse raise ValueError, so the free check and onboarding crashed with a server error.
    # The same happened for a broken schema type or a broken Sitemap line in robots.txt.
    from marketing_ai import site_audit
    html = ('<html><head><title>Joe\'s AC</title>'
            '<script type="application/ld+json">{"@type": "http://[bad"}</script></head>'
            '<body itemscope itemtype="http://[x/LocalBusiness"><h1>Joe\'s AC</h1>'
            '<a href="http://[oops">Deals</a><a href="//[::1">x</a><a href="/faq">FAQ</a>'
            '<a href="/about">About</a></body></html>')
    pages = {"https://joesac.com": html, "https://joesac.com/faq": "<h2>Do you fix heat pumps?</h2>",
             "https://joesac.com/about": "<p>About us</p>",
             "https://joesac.com/robots.txt": "User-agent: *\nSitemap: https://[bad/sitemap.xml\n"}
    monkeypatch.setattr(site_audit, "_fetch",
                        lambda url, timeout=15, **kw: (200, pages[url]) if url in pages else (404, ""))
    a = site_audit.audit("joesac.com")
    assert a["title"] == "Joe's AC" and a["internal_links"] == 2
    assert a["faq_page"]["url"] == "https://joesac.com/faq"
    assert a["sitemap_found"] is False
    assert [p["url"] for p in site_audit.crawl("joesac.com")] == [
        "https://joesac.com", "https://joesac.com/faq", "https://joesac.com/about"]
    assert site_audit.is_public_url("https://[bad/sitemap.xml") is False


def test_setup_page_website_box_fixes_typed_punctuation_like_the_free_check():
    from marketing_ai.dashboard import website
    assert website("joesac.com,") == "https://joesac.com"
    assert website("<joesac.com>") == "https://joesac.com"
    assert website('"joesac.com".') == "https://joesac.com"
    assert website("https//joesac.com") == "https://joesac.com"
    assert website("HTTPS:/joesac.com/") == "https://joesac.com"
    assert website("http:///joesac.com") == "http://joesac.com"
    assert website(" www.joes.com ") == "https://www.joes.com"
    assert website("http://joes.com/menu") == "http://joes.com/menu"
    assert website("httpster.com") == "https://httpster.com"
    assert website("") == ""
