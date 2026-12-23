"""One-off site check for any URL, client or not.

The technical audit is free (plain HTTP requests, no AI). Asking AI assistants
about the business is optional and costs money, so it only runs when a business
name and buyer questions are given. Without them, AI visibility is reported as
"not measured" rather than scored as zero.
"""
import json
import uuid
from datetime import datetime

from . import config, geo, llm, site_audit
from .brand import Brand

CHECKS_DIR = config.DATA_DIR / "checks"

# What to do about each failed signal. Keyed by the start of the signal label in geo.score().
FIXES = {
    "Recommended in": "AI assistants aren't naming this business for these questions yet. Get listed on the directories they cite, and work through the fixes below.",
    "Business schema": "Add LocalBusiness JSON-LD to the homepage with the name, address, phone, hours and service area. AI tools use it to confirm who the business is.",
    "AI crawlers allowed": "robots.txt blocks AI crawlers from the whole site. Remove the Disallow: / rule for GPTBot, ClaudeBot, PerplexityBot and the rest so AI tools can read it.",
    "Sitemap": "Nothing found at /sitemap.xml. Publish one (or check it lives somewhere else and is listed in robots.txt) so crawlers find every page.",
    "llms.txt": "Nothing found at /llms.txt. Add a short plain-text summary of the business and its key pages, written for AI tools.",
    "HTTPS": "Serve the site over HTTPS. Browsers and search engines flag sites without it.",
    "robots.txt": "Nothing found at /robots.txt. Add one that allows crawlers and points to the sitemap.",
    "Title and meta": "Keep the page title 10 to 60 characters and the meta description 50 to 160, naming the main service and the city.",
    "Clear H1": "Give the homepage one H1 that says what the business does and where.",
    "Enough text": "Add more real copy to the homepage (500+ words): services, service area, prices if public, and what makes the business different.",
    "FAQ content": "Add an FAQ (on the homepage or a linked /faq page) that answers what customers really ask, with each question as a heading or dropdown ending in \"?\". FAQPage schema helps too. AI answers quote FAQs often.",
    "Image alt text": "Add short, descriptive alt text to the images that are missing it.",
    "Internal links": "Link the homepage to the key pages: services, about, contact, areas served.",
}


def _fix_for(label: str) -> str:
    return next((fix for key, fix in FIXES.items() if label.startswith(key)), "")


def run(url: str, name: str = "", questions: list[str] | None = None, log=print) -> str:
    """Audit a URL, optionally ask AI about it, save the report, return its id."""
    url = url.strip()
    questions = [q.strip() for q in (questions or []) if q.strip()][:5]
    log(f"Loading {url} plus robots.txt, sitemap.xml and llms.txt")
    audit = site_audit.audit(url)
    if "error" in audit:
        hint = "" if "public website" in audit["error"] else " The site may be down or blocking automated requests."
        raise ValueError(audit["error"] + hint)
    words, links = audit["word_count"], audit["internal_links"]
    log(f"Read the homepage: {words} word{'s' if words != 1 else ''}, "
        f"{links} internal link{'s' if links != 1 else ''}")

    brand = Brand("site-check", {"name": name.strip() or audit["url"], "website": audit["url"], "geo_queries": questions})
    answers, cost = [], 0.0
    if name.strip() and questions:
        llm.reset_usage()
        log(f"Asking AI with live web search {len(questions)} buyer question{'s' if len(questions) != 1 else ''}")
        answers = geo.ask_assistants(brand)
        cost = llm.usage_summary()["cost_usd"]
        log(f"AI answers done. Estimated cost ${cost:.2f}")

    result = geo.score(brand, audit, answers)
    ai_measured = bool(answers)
    if not ai_measured:  # Don't count a test we didn't run as a zero.
        result["groups"].pop("AI visibility")
        result["platforms"] = {p: "not measured" for p in result["platforms"]}
    points = sum(g["points"] for g in result["groups"].values())
    max_points = sum(g["max"] for g in result["groups"].values())

    issues, passed = [], []
    for group, g in result["groups"].items():
        for s in g["signals"]:
            if s["points"] >= s["max"]:
                passed.append({**s, "group": group})
            else:
                issues.append({**s, "group": group, "lost": round(s["max"] - s["points"], 1), "fix": _fix_for(s["label"])})
    issues.sort(key=lambda s: -s["lost"])

    audit.pop("visible_text_sample", None)
    check_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    report = {"id": check_id, "created_at": datetime.now().isoformat(timespec="seconds"), "url": audit["url"],
              "name": name.strip(), "questions": questions, "ai_measured": ai_measured, "cost_usd": cost,
              "points": round(points), "max_points": max_points, "pct": round(100 * points / max_points) if max_points else 0,
              "groups": result["groups"], "platforms": result["platforms"], "answers": result["answers"],
              "issues": issues, "passed": passed, "audit": audit}
    CHECKS_DIR.mkdir(parents=True, exist_ok=True)
    (CHECKS_DIR / f"{check_id}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(f"Report saved: {round(points)} of {max_points} points, {len(issues)} thing{'s' if len(issues) != 1 else ''} to fix")
    return check_id


def load(check_id: str) -> dict | None:
    path = CHECKS_DIR / f"{check_id}.json"
    if path.parent != CHECKS_DIR or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def recent(limit: int = 8) -> list[dict]:
    if not CHECKS_DIR.exists():
        return []
    files = sorted(CHECKS_DIR.glob("*.json"), reverse=True)[:limit]
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]
