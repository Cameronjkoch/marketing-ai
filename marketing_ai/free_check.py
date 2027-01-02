"""Free public "Does AI recommend you?" check, the lead magnet on app.ravenmarkx.com/free-check.

Flow, built so AI money is only spent on people who leave an email:
  1. Visitor gives a website, business name, business type and (optionally) a city. We run the free
     website audit (plain HTTP requests, no AI) and save a row.
  2. Visitor gives an email. That row becomes a lead. If the caps allow, we ask AI three
     buyer questions in the background.
  3. The report page shows whether AI named them, who it named instead, and the top fixes.

Caps (each AI check costs a few cents on Azure), counted in SQLite so a restart can't reset them:
  FREE_CHECK_DAILY_CAP   AI checks per day for everyone together (default 25)
  FREE_CHECK_PER_IP      AI checks per visitor IP per 24 hours (default 2)
  FREE_CHECK_PER_EMAIL   AI checks per email per 24 hours (default 2)
  FREE_CHECK_AUDIT_CAP   free website audits per day for everyone together (default 300)
"""
import json
import os
import re
import secrets
import sqlite3
import threading
import traceback
from datetime import datetime, timedelta

from . import config, geo, llm
from .brand import Brand

SCHEMA = """
CREATE TABLE IF NOT EXISTS free_checks (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    ip TEXT NOT NULL,
    url TEXT NOT NULL,
    business_name TEXT NOT NULL,
    city TEXT NOT NULL,
    business_type TEXT NOT NULL,
    audit TEXT NOT NULL,
    email TEXT,
    email_at TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    ai_started_at TEXT,
    result TEXT,
    error TEXT NOT NULL DEFAULT '',
    cost_usd REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_free_checks_ip ON free_checks(ip, ai_started_at);
CREATE INDEX IF NOT EXISTS idx_free_checks_email ON free_checks(email);
"""

STALE_MINUTES = 10  # a check still "running" after this died with a restart; show what we have
_ai_lock = threading.Lock()  # one AI check at a time: keeps cost tracking clean and spreads load

# Plain-English fixes for business owners. Keyed by the start of the signal label in geo.score().
PLAIN_FIXES = {
    "Business schema": ("Add your business details in a format AI can read",
                        "Ask whoever runs your website to add your business name, address, phone number and hours to the "
                        "homepage in the standard format search engines read (it's called schema markup). It helps AI "
                        "tools confirm who you are."),
    "AI crawlers allowed": ("Let AI tools read your website",
                            "Your website tells AI tools like ChatGPT to stay out. Ask your web person to remove that "
                            "block so they can read your pages."),
    "Sitemap": ("Add a list of your pages",
                "A sitemap is a simple list of every page on your site. It helps search engines and AI tools find all "
                "of them. Your web person or website builder can create one."),
    "llms.txt": ("Add a short summary written for AI",
                 "Add a small text file to your site that says who you are, what you do and where you work. It gives "
                 "AI tools a quick, accurate summary of your business."),
    "HTTPS": ("Make your site secure",
              "Your site doesn't use a secure connection (the lock icon in the browser). Browsers warn visitors about "
              "sites without it."),
    "robots.txt": ("Add a robots file",
                   "This small file tells search engines and AI tools which pages they may read and where to find your "
                   "list of pages."),
    "Title and meta": ("Fix how your site shows up in search results",
                       "Your page title and the short description under it should say what you do and where, in a "
                       "sentence or two."),
    "Clear H1": ("Add a clear headline",
                 "Your homepage should open with one headline that says what you do and where."),
    "Enough text": ("Say more on your homepage",
                    "AI tools can only repeat what they can read. Add a few short paragraphs about your services, the "
                    "area you serve and what makes you different."),
    "FAQ content": ("Answer the questions customers ask",
                    "Add a section with the questions customers really ask you, and your answers. AI tools often pull "
                    "answers from sections like this."),
    "Image alt text": ("Describe your photos",
                       "Add a short description to each photo on your site so search engines and AI tools know what it "
                       "shows."),
    "Internal links": ("Link to your main pages",
                       "Link your homepage to your services, about and contact pages so every page gets found."),
}

# The same fixes for a business with no city (online shops, software companies). The wording above
# talks about "where" and "the area you serve", which reads wrong to someone who sells everywhere.
PLAIN_FIXES_ONLINE = {
    "Business schema": ("Add your business details in a format AI can read",
                        "Ask whoever runs your website to add your business name, what you sell, your website address "
                        "and how to reach you to the homepage in the standard format search engines read (it's called "
                        "schema markup). It helps AI tools confirm who you are."),
    "llms.txt": ("Add a short summary written for AI",
                 "Add a small text file to your site that says who you are, what you do and who it's for. It gives "
                 "AI tools a quick, accurate summary of your business."),
    "Title and meta": ("Fix how your site shows up in search results",
                       "Your page title and the short description under it should say what you do and who it's for, "
                       "in a sentence or two."),
    "Clear H1": ("Add a clear headline",
                 "Your homepage should open with one headline that says what you do and who it's for."),
    "Enough text": ("Say more on your homepage",
                    "AI tools can only repeat what they can read. Add a few short paragraphs about what you sell, who "
                    "it's for and what makes you different."),
}

# Typed in the city box by a business with no single town. Treated as no city.
NO_PLACE = {"online", "online only", "online store", "online shop", "internet", "web", "nationwide", "national",
            "usa", "us", "u.s", "u.s.a", "united states", "anywhere", "everywhere", "worldwide", "global", "remote",
            "n/a", "na", "none", "-", "united states of america", "ships nationwide", "nationwide shipping",
            "worldwide shipping", "ships worldwide"}
# Words that join two no-place answers ("Online, USA", "Online / Nationwide", "USA & worldwide").
_PLACE_JOIN_RE = re.compile(r"\s*(?:[,/&+()]|\band\b|\bor\b)\s*", re.IGNORECASE)


def _no_place(place: str) -> bool:
    """True when the city box holds only words for "no single town", alone or joined."""
    def one(part: str) -> bool:
        part = part.strip(" .,;:!?")
        return part in NO_PLACE or " ".join(part.replace("-", " ").split()) in NO_PLACE
    parts = [p for p in _PLACE_JOIN_RE.split(place) if p.strip(" .,;:!?")]
    return one(place) or (bool(parts) and all(one(p) for p in parts))
# Real business names use "!", "#", ":" and dashes ("Yo! Sushi", "Joe's Pizza #2", "Smith Dental: Kids",
# "N.A.I.L. — Neeley AI Leadership Club", and phones turn "--" into "—"). Mention matching ignores them.
# People also paste a name the way their page title shows it ("Joe's AC | Heating & Cooling", and
# Brand.names() splits on " | ") and write the trade with % or ; ("100% organic bakery").
# Names copied from a site's own title often carry a trademark sign ("Kwik Kar®", "Dream Dinners™",
# "© Joe's AC"). Mention matching drops those too, so "Kwik Kar®" still counts when AI writes "Kwik Kar".
# A degree sign or a dollar sign is part of some real names ("360° Fitness", "Ca$h 4 Cars", "$5 Haircuts").
# Both used to get "Please keep the business name to plain words". Mention matching drops them too.
# Still no < > = @ or other characters that could start markup or a spreadsheet formula. Quote marks are
# allowed, since a nickname in quotes is common ('Tacos "El Rey"'), and every page escapes them.
_TEXT_RE = re.compile(r"^[\w .,&'\"/()+!#:?|;%*$\u00b0\u2013\u2014\u00ae\u2122\u00a9\u2120-]+$", re.UNICODE)


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def caps() -> dict:
    return {"daily": _int_env("FREE_CHECK_DAILY_CAP", 25), "per_ip": _int_env("FREE_CHECK_PER_IP", 2),
            "per_email": _int_env("FREE_CHECK_PER_EMAIL", 2), "audits": _int_env("FREE_CHECK_AUDIT_CAP", 300)}


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)  # we manage transactions ourselves
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _now() -> datetime:
    return datetime.now()


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


# ---------- Inputs ----------

def tidy_url(url: str) -> str:
    """A website address as people type or paste it, with stray punctuation and a mistyped https://
    fixed. Used by the free check and by setup (/onboard), so both read "joesac.com," the same way."""
    url = (url or "").strip()
    # Punctuation typed or pasted around the address ("joesac.com,", "joesac.com." after a phone's double
    # space, "<joesac.com>", "\"joesac.com\"") became part of the host, the audit failed and the visitor was
    # told "We couldn't open that website". Strip end punctuation and quotes or brackets around it.
    for _ in range(3):
        url = url.rstrip(".,;:!?").strip("\"'<>[]")
        if url.startswith("(") and url.endswith(")"):
            url = url[1:-1]
    # A mistyped "https://" ("https//joesac.com", "https:/joesac.com", "https:joesac.com", a phone's
    # "https;//" or "http:///") got a second https:// in front, so the host read "https" and the visitor
    # was told "We couldn't open that website". Rewrite it as a proper scheme. It needs a ":", ";" or "/"
    # right after http(s), so a site whose name starts with those letters (httpster.com) is left alone.
    url = re.sub(r"^(https?)(?:[:;]+/*|/+)(?=[^/])", lambda m: m.group(1).lower() + "://", url,
                 count=1, flags=re.IGNORECASE)
    return url


def clean_inputs(form) -> tuple[dict, str]:
    """Returns (values, error). Error is a plain sentence for the visitor, or ''."""
    v = {k: " ".join((form.get(k) or "").split()) for k in ("url", "business_name", "city", "business_type")}
    # Phones type curly apostrophes and quotes by default ("Joe’s AC", "Coeur d’Alene", "Hart’s “Best” BBQ").
    # Store them as plain ones.
    v = {k: val.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
         for k, val in v.items()}
    if not v["url"] or not v["business_name"] or not v["business_type"]:
        return v, "Fill in your website, business name and what you do so we know what to ask AI."
    # City is optional. Online shops and software companies leave it blank or type "online".
    # "Online!", "Nationwide," and "online-only" count too, so end punctuation and dashes are ignored here.
    place = v["city"].lower().strip(" .,;:!?")
    # Two such words joined ("Online, USA", "Online / Nationwide") count too. Before, AI was asked
    # "What's the best candle shop in Online, USA?".
    if _no_place(place):
        v["city"] = ""
    # A full stop or comma typed after the city ("Denver.", "Austin, TX," and phones add "." after a
    # double space) went into every question: "What's the best plumber in Denver.?". Abbreviations
    # that end in a dot after a single letter ("Washington D.C.") keep it.
    v["city"] = re.sub(r"(?<![.\s]\w)\.+$", "", v["city"].rstrip(" ,;:!?")).rstrip(" ,;:!?")
    url = tidy_url(v["url"])
    v["url"] = url
    if " " in url or "." not in url or len(url) > 200:
        return v, "That website doesn't look right. Try something like yourbusiness.com."
    # An email typed in the website box ("jane@gmail.com") would audit gmail.com and report on it as
    # theirs. Only the address part counts, so a page path with "@" (medium.com/@joe) still works.
    host_part = re.sub(r"^(?:https?:)?//", "", re.sub(r"^mailto:", "", url, flags=re.IGNORECASE),
                       flags=re.IGNORECASE).split("/")[0]
    if url.lower().startswith("mailto:") or "@" in host_part:
        return v, "That looks like an email address. Enter your website instead, like yourbusiness.com."
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    v["url"] = url
    for key, label, most in (("business_name", "business name", 80), ("city", "city", 60), ("business_type", "type of business", 60)):
        if key == "city" and not v[key]:
            continue
        if len(v[key]) > most or not _TEXT_RE.match(v[key]):
            return v, f"Please keep the {label} to plain words, under {most} characters."
    return v, ""


# People answer "What you do" as a sentence ("A plumber", "We are a bakery", "I'm a dentist.", "We are
# plumbers", "Our bakery", "We sell candles"). Those words before the trade would read "What's the best a
# plumber in Denver?" or "Can you recommend a good our bakery near Reno?", so they are dropped. The article
# or "our"/"my" is optional after "we are" and the like, required when it stands alone.
_TYPE_LEAD_RE = re.compile(r"^(?:(?:we are|we're|i am|i'm|we run|i run|we own|i own|we sell|i sell|we make|i make"
                           r"|we offer|i offer|we provide|i provide|we do|i do)\s+(?:(?:an?|the|our|my)\s+)?"
                           r"|(?:an?|the|our|my)\s+)(?=\S)", re.IGNORECASE)


def _type_words(business_type: str) -> str:
    t = " ".join(business_type.replace("’", "'").split()).strip(" .!?,:;")
    rest = _TYPE_LEAD_RE.sub("", t, count=1)
    return rest if rest.strip(" .!?,:;-") else t


# "What you do" is often typed with the town in it ("Plumber in Denver", "HVAC company serving Fort Worth")
# while the city box also says Denver, so the questions read "What's the best plumber in Denver in Denver?".
# The place is dropped only when it is the same town as the city box, so "Pizza near the lake" stays.
_TYPE_PLACE_RE = re.compile(r"\s*,?\s+(?:(?:based|located)\s+in|in|near|serving|around)\s+(.+)$", re.IGNORECASE)


def _drop_own_city(type_words: str, city: str) -> str:
    key = lambda s: " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())  # noqa: E731
    towns = {key(city), key(city.split(",")[0])} - {""}
    m = _TYPE_PLACE_RE.search(type_words)
    while m:
        place = m.group(1)
        if key(place) in towns or key(place.split(",")[0]) in towns:
            rest = type_words[:m.start()].strip(" ,")
            return rest if rest else type_words
        m = _TYPE_PLACE_RE.search(type_words, m.start() + 1)
    return type_words


# "What you do" is often typed as a plural ("Plumbers", "We are dentists", "Roofing contractors"), and the
# singular templates read "Can you recommend a good plumbers near Denver?" in the report and to AI. Words
# that end in s but aren't plurals (glass, business, bus, tennis, logistics, news) keep the singular wording.
_NOT_PLURAL = {"gas", "canvas", "news", "series", "species", "christmas", "atlas", "lens", "chaos", "sales",
               "yes", "this", "his", "plus", "pilates"}
# Most words ending in "ics" name a field (logistics, orthodontics, electronics), but these name people,
# so "Auto mechanics" asked AI "What's the best auto mechanics in Denver?".
_PLURAL_ICS = {"mechanics", "medics", "paramedics"}


# "Attorneys at law" and "Counselor at law" are job titles, not the field "law". Before, "law" got "firm"
# ("What's the best attorneys at law firm in Reno?") and the plural "attorneys" was missed, so the title is
# read by the word before "at law".
_AT_LAW_RE = re.compile(r"(?:\s+|-)at[\s-]+law$", re.IGNORECASE)


def _is_plural(type_words: str) -> bool:
    # Only the trade counts, not a place or phrase after it ("Plumber in Dallas", "Bank of Texas")
    m = _TYPE_PLACE_RE.search(type_words)
    trade = re.split(r"\s+of\s+", type_words[:m.start()] if m and m.start() else type_words, maxsplit=1)[0]
    trade = _AT_LAW_RE.sub("", trade.rstrip())
    words = re.findall(r"[a-z']+", trade.lower())
    if not words:
        return False
    last = words[-1]
    if last in _PLURAL_ICS:
        return True
    return len(last) > 3 and last.endswith("s") and not last.endswith(("ss", "us", "is", "ics", "'s")) \
        and last not in _NOT_PLURAL


# "What you do" is often typed as the work itself ("Plumbing", "Landscaping", "Pet grooming"), and the
# questions read "Can you recommend a good plumbing near Denver?" in the report and to AI. A trade that
# ends in an -ing activity gets "service" after it. These -ing words are things, not work, so they stay.
_ING_THINGS = {"clothing", "bedding", "lighting", "building", "wedding", "ceiling", "pudding", "stuffing",
               "icing", "frosting", "seasoning", "dressing", "bowling", "skating", "camping", "shopping",
               "dining", "fishing", "boxing", "thing", "something", "everything", "nothing", "evening",
               "morning", "spring", "string", "ring", "king", "wing", "swing", "sling", "bling", "sing"}


# The work is also often typed as a field with no -ing ("Real estate", "Pest control", "Lawn care",
# "Family law", "Auto repair"), and read "Can you recommend a good real estate near Denver?". These last
# words get the noun a customer would ask for. "care" only with a city: an online "Skin care" brand sells
# products, so "the best skin care service" would ask the wrong question.
# "HVAC" alone asked "Can you recommend a good HVAC near Waco?", so it gets "company".
# Medical fields typed as the field ("Orthodontics", "Dermatology", "Pediatrics") asked "a good orthodontics
# near Denver?", so they get "practice". "Dance" gets "studio" and "Logistics" gets "company".
# "Yoga" and "Pilates" asked "a good yoga near Denver?", so they get "studio". "Veterinary" and
# "Acupuncture" get "clinic", and "Dental" (a word that never stands alone) gets "office".
# "Electrical" asked "What's the best electrical in Boise?", so it gets "contractor". "Tattoo" asked "the best
# tattoo in Boise?", so it gets "shop", but only with a city, like "care": an online "Temporary tattoo" brand
# sells products.
_FIELD_NOUNS = {"repair": "service", "removal": "service", "control": "service", "design": "service",
                "preparation": "service", "prep": "service", "therapy": "service", "photography": "service",
                "insurance": "service", "installation": "service", "maintenance": "service",
                "restoration": "service", "inspection": "service", "renovation": "service",
                "management": "service", "care": "service", "law": "firm", "estate": "agent",
                "dentistry": "practice", "chiropractic": "office", "hvac": "company",
                "orthodontics": "practice", "pediatrics": "practice", "dermatology": "practice",
                "optometry": "practice", "podiatry": "practice", "audiology": "practice",
                "dance": "studio", "logistics": "company", "yoga": "studio", "pilates": "studio",
                "veterinary": "clinic", "acupuncture": "clinic", "dental": "office",
                "electrical": "contractor", "tattoo": "shop"}
# Field words that get their noun only for a local business (a city was given).
_LOCAL_ONLY_NOUNS = {"care", "tattoo"}


def _as_service(type_words: str, local: bool = True) -> str:
    m = _TYPE_PLACE_RE.search(type_words)
    cut = m.start() if m and m.start() else len(type_words)
    trade, rest = type_words[:cut], type_words[cut:]
    if re.search(r"\s+of\s+", trade, re.IGNORECASE) or _AT_LAW_RE.search(trade.rstrip()):
        return type_words
    words = re.findall(r"[A-Za-z']+", trade)
    last = words[-1].lower() if words else ""
    if len(last) > 4 and last.endswith("ing") and last not in _ING_THINGS and trade.rstrip()[-1:].isalpha():
        return f"{trade.rstrip()} service{rest}"
    noun = _FIELD_NOUNS.get(last)
    if noun and (local or last not in _LOCAL_ONLY_NOUNS) and trade.rstrip()[-1:].isalpha():
        return f"{trade.rstrip()} {noun}{rest}"
    return type_words


def questions(city: str, business_type: str) -> list[str]:
    """Three questions a customer might type into ChatGPT. Templates, so they cost nothing to make."""
    # Lowercase for a natural sentence, but keep acronyms (AI, AC, HVAC) and brand spellings with a
    # capital after the first letter (iPhone, QuickBooks, CrossFit, eBay) as typed.
    t = " ".join(w if any(ch.isupper() for ch in w[1:]) or (len(w) > 1 and w.isupper()) else w.lower()
                 for w in _type_words(business_type).split())
    c = city.strip()
    if c:
        t = _drop_own_city(t, c)
    t = _as_service(t, local=bool(c))
    if _is_plural(t):
        if not c:
            return [f"What are the best {t}?",
                    f"Can you recommend good {t}?",
                    f"Which {t} have the best reviews?"]
        return [f"What are the best {t} in {c}?",
                f"Can you recommend good {t} near {c}?",
                f"Which {t} in {c} have the best reviews?"]
    if not c:  # online or nationwide business: ask without a place
        return [f"What's the best {t}?",
                f"Can you recommend a good {t}?",
                f"Which {t} has the best reviews?"]
    return [f"What's the best {t} in {c}?",
            f"Can you recommend a good {t} near {c}?",
            f"Which {t} in {c} has the best reviews?"]


# ---------- Storage and caps ----------

def audits_today() -> int:
    start = _iso(_now().replace(hour=0, minute=0, second=0, microsecond=0))
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM free_checks WHERE created_at >= ?", (start,)).fetchone()[0]


def create(values: dict, ip: str, audit: dict) -> str:
    check_id = secrets.token_urlsafe(12)
    audit = {k: v for k, v in audit.items() if k != "visible_text_sample"}
    with connect() as conn:
        conn.execute("INSERT INTO free_checks (id, created_at, ip, url, business_name, city, business_type, audit) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (check_id, _iso(_now()), ip, values["url"], values["business_name"], values["city"],
                      values["business_type"], json.dumps(audit)))
    return check_id


def get(check_id: str) -> dict | None:
    if not check_id or len(check_id) > 40:
        return None
    with connect() as conn:
        row = conn.execute("SELECT * FROM free_checks WHERE id = ?", (check_id,)).fetchone()
    if not row:
        return None
    r = dict(row)
    r["audit"] = json.loads(r["audit"])
    r["result"] = json.loads(r["result"]) if r["result"] else None
    if r["status"] == "running" and r["ai_started_at"] and \
            datetime.fromisoformat(r["ai_started_at"]) < _now() - timedelta(minutes=STALE_MINUTES):
        r["status"], r["error"] = "failed", r["error"] or "The check stopped before it finished."
    return r


def claim_ai(check_id: str, email: str) -> str:
    """Save the email (the lead) and, if every cap allows, mark the AI check as running.
    Returns "start" when the AI check may start now, "" when it already started earlier,
    or the reason it can't ("daily", "visitor", "missing"). Done in one locked
    transaction so two visitors can't both take the last slot of the day."""
    c, now = caps(), _now()
    day_start, day_ago = _iso(now.replace(hour=0, minute=0, second=0, microsecond=0)), _iso(now - timedelta(hours=24))
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT ip, status, email FROM free_checks WHERE id = ?", (check_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return "missing"
        if row["status"] != "new":  # already started or done; keep the first email
            conn.execute("ROLLBACK")
            return ""
        conn.execute("UPDATE free_checks SET email = ?, email_at = ? WHERE id = ?", (email, _iso(now), check_id))
        count = lambda sql, *a: conn.execute(sql, a).fetchone()[0]  # noqa: E731
        reason = ""
        if c["daily"] <= 0 or count("SELECT COUNT(*) FROM free_checks WHERE ai_started_at >= ?", day_start) >= c["daily"]:
            reason = "daily"
        elif count("SELECT COUNT(*) FROM free_checks WHERE ip = ? AND ai_started_at >= ?", row["ip"], day_ago) >= c["per_ip"]:
            reason = "visitor"
        elif count("SELECT COUNT(*) FROM free_checks WHERE email = ? AND ai_started_at >= ?", email, day_ago) >= c["per_email"]:
            reason = "visitor"
        if reason:
            conn.execute("UPDATE free_checks SET status = 'capped', error = ? WHERE id = ?", (reason, check_id))
        else:
            conn.execute("UPDATE free_checks SET status = 'running', ai_started_at = ? WHERE id = ?", (_iso(now), check_id))
        conn.execute("COMMIT")
        return reason or "start"
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _finish(check_id: str, status: str, result: dict | None = None, error: str = "", cost: float = 0.0):
    with connect() as conn:
        conn.execute("UPDATE free_checks SET status = ?, result = ?, error = ?, cost_usd = ? WHERE id = ?",
                     (status, json.dumps(result) if result is not None else None, error[:500], cost, check_id))


def leads(limit: int = 1000) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT id, email, email_at, business_name, url, city, business_type, status, cost_usd, ip "
                            "FROM free_checks WHERE email IS NOT NULL ORDER BY email_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


# ---------- The AI part ----------

def _brand(r: dict) -> Brand:
    return Brand("free-check", {"name": r["business_name"], "website": r["url"], "city": r["city"],
                                "geo_queries": questions(r["city"], r["business_type"])})


def run_ai(check_id: str):
    """Ask AI the three questions and save the answers. Runs in a background thread."""
    r = get(check_id)
    if not r or r["status"] != "running":
        return
    try:
        with _ai_lock:
            before = llm.usage_summary()["cost_usd"]
            answers = geo.ask_assistants(_brand(r))
            cost = round(llm.usage_summary()["cost_usd"] - before, 4)
        slim = [{"query": a["query"], "mentioned": bool(a["mentioned"]), "businesses": (a.get("businesses") or [])[:5]}
                for a in answers]
        _finish(check_id, "done", {"answers": slim}, cost=cost)
    except Exception as e:
        traceback.print_exc()
        _finish(check_id, "failed", error=str(e))


def spawn(check_id: str):
    threading.Thread(target=run_ai, args=(check_id,), daemon=True).start()


# ---------- What the visitor sees ----------

def fixes(r: dict, limit: int = 3) -> list[dict]:
    """Top website fixes, biggest first, in plain words."""
    scored = geo.score(_brand(r), r["audit"], [])
    out = []
    for group in ("Technical setup", "Content readiness"):
        for s in scored["groups"][group]["signals"]:
            if s["points"] < s["max"]:
                key = next((k for k in PLAIN_FIXES if s["label"].startswith(k)), None)
                if key:
                    plain = (not (r.get("city") or "").strip() and PLAIN_FIXES_ONLINE.get(key)) or PLAIN_FIXES[key]
                    out.append({"key": key, "title": plain[0], "how": plain[1], "lost": s["max"] - s["points"]})
    out.sort(key=lambda f: -f["lost"])
    return out[:limit]


# What Ravenmark itself drafts for a fix (see agents/visibility.py). Only fixes it really drafts are listed.
RAVENMARK_DRAFTS = {
    "Title and meta": "Ravenmark writes a new page title and description for you to approve.",
    "Business schema": "Ravenmark writes that code for you, ready for your web person to paste in.",
}


def first_step(fixes_: list[dict]) -> str:
    """One plain sentence on what Ravenmark would do first, based only on the website fixes found."""
    if not fixes_:
        return ""
    top = fixes_[0]
    line = f"If you joined, Ravenmark would start with fix 1 ({top['title']}), because it's the biggest gap we found on your site."
    extra = RAVENMARK_DRAFTS.get(top.get("key", ""))
    return f"{line} {extra}" if extra else line


def fix_count(r: dict) -> int:
    return len(fixes(r, limit=99))


def summary(r: dict) -> dict:
    """Headline numbers for the report."""
    answers = (r.get("result") or {}).get("answers") or []
    hits = sum(a["mentioned"] for a in answers)
    # Each answer's list is already deduped, but two answers can write one business differently
    # ("Joe’s AC" and "joe's ac."), so the combined list matches names the way mention matching does.
    others, seen = [], set()
    for a in answers:
        for b in a["businesses"]:
            key = geo._norm(b)
            if key and key not in seen:
                seen.add(key)
                others.append(b)
    return {"answers": answers, "asked": len(answers), "hits": hits, "others": others[:6]}
