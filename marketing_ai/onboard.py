"""Onboard a new client from their website URL.

Reads the site, pulls out facts, and writes the client folder: a profile plus
context docs (product info, competitors, strategy, 30-day calendar).

The rule that makes this different from tools that guess: every fact must come
with a word-for-word quote from a page we actually downloaded. We check each
quote ourselves. A fact whose quote isn't on the page is not used. It goes on
the "ask the client" list instead.
"""
import re
import unicodedata
from datetime import date

from . import brand as brands
from . import config, llm, site_audit

SOURCED = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "value": {"type": "string"},
            "quote": {"type": "string", "description": "Exact words copied from the page text that prove it."},
            "page_url": {"type": "string"},
        },
        "required": ["value", "quote", "page_url"],
        "additionalProperties": False,
    },
}

FACTS_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "industry": {"type": "string"},
        "description": SOURCED,
        "phone": SOURCED,
        "hours": SOURCED,
        "address": SOURCED,
        "services": SOURCED,
        "service_area": SOURCED,
        "differentiators": SOURCED,
        "offers": SOURCED,
        "audience_clues": SOURCED,
        "questions_to_ask_client": {
            "type": "array",
            "description": "Important things a marketer needs that the site does not say.",
            "items": {"type": "string"},
        },
    },
    "required": ["name", "industry", "description", "phone", "hours", "address", "services",
                 "service_area", "differentiators", "offers", "audience_clues", "questions_to_ask_client"],
    "additionalProperties": False,
}

COMPETITOR_SCHEMA = {
    "type": "object",
    "properties": {
        "competitors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "website": {"type": "string"},
                    "what_they_push": {"type": "string"},
                    "source_url": {"type": "string"},
                },
                "required": ["name", "website", "what_they_push", "source_url"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["competitors"],
    "additionalProperties": False,
}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "strategy_markdown": {"type": "string"},
        "calendar": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day": {"type": "integer"},
                    "channel": {"type": "string"},
                    "idea": {"type": "string"},
                },
                "required": ["day", "channel", "idea"],
                "additionalProperties": False,
            },
        },
        "geo_queries": {
            "type": "array",
            "description": "5 questions real local customers would ask an AI assistant.",
            "items": {"type": "string"},
        },
    },
    "required": ["strategy_markdown", "calendar", "geo_queries"],
    "additionalProperties": False,
}


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def _verify(items: list[dict], pages: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """Split items into (quote found on a page, quote not found)."""
    all_text = " ".join(pages.values())
    ok, bad = [], []
    for item in items:
        quote = _norm(item["quote"])
        page = _norm(pages.get(item["page_url"], all_text))
        (ok if quote and (quote in page or quote in _norm(all_text)) else bad).append(item)
    return ok, bad


def slugify(name: str) -> str:
    """Folder name for a business. Accented letters keep their plain letter and apostrophes are dropped,
    so "Café Olé" is "cafe-ole" and "Zoë’s Kitchen" is "zoes-kitchen". Before, they were cut out
    ("caf-ol", "zo-s-kitchen")."""
    s = unicodedata.normalize("NFKD", name.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"['\u2019\u2018\u02bc]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40].strip("-")


def unique_slug(slug: str) -> str:
    """A folder name no other business uses, so one customer can never overwrite another's.
    A long name is cut to make room for the number, and a hyphen left at the cut is dropped,
    so the second business never gets an address like "...-family--2"."""
    base = slug or "business"
    short = base[:36].rstrip("-") or "business"
    n, out = 1, base
    while (config.CLIENTS_DIR / out).exists():
        n += 1
        out = f"{short}-{n}"
    return out


def onboard(url: str, slug: str = "", city: str = "", log=print, unique: bool = False) -> str:
    log(f"Reading {url} ...")
    pages = site_audit.crawl(url)
    if not pages:
        raise llm.AgentError(f"Could not load {url}. Check the address.")
    page_text = {p["url"]: p["text"] for p in pages}
    log(f"Read {len(pages)} page{'s' if len(pages) != 1 else ''}")  # one-page sites are common

    corpus = "\n\n".join(f"## PAGE {p['url']}\nTitle: {p['title']}\n{p['text'][:6000]}" for p in pages)
    system = ("You extract facts about a business from its own website for a marketing agency. "
              "You never guess. If the pages don't say something, leave that list empty and add a "
              "question for the client instead.")
    facts = llm.structured(
        system,
        "Extract facts about this business from the pages below. For every item, copy an exact "
        "quote from the page text that proves it, and give the page URL. Do not paraphrase "
        "quotes. Do not infer services, areas, or offers that are not written on the page.\n\n"
        + corpus,
        FACTS_SCHEMA,
        effort="high",
    )

    sourced, rejected = {}, []
    for key in ("description", "phone", "hours", "address", "services", "service_area",
                "differentiators", "offers", "audience_clues"):
        ok, bad = _verify(facts[key], page_text)
        sourced[key] = ok
        rejected += [f"{key}: {b['value']}" for b in bad]
    kept = sum(len(v) for v in sourced.values())
    log(f"Kept {kept} fact{'s' if kept != 1 else ''} with verified quotes, "
        f"set aside {len(rejected)} that could not be verified")

    name = facts["name"].strip() or slug
    slug = slug or slugify(name)
    if unique:
        slug = unique_slug(slug)
    first = lambda k: sourced[k][0]["value"] if sourced[k] else ""
    values = lambda k: [i["value"] for i in sourced[k]]

    profile = {
        "name": name,
        "owner": "",
        "industry": facts["industry"],
        "city": city or first("address"),
        "website": url,
        "phone": first("phone"),
        "hours": first("hours"),
        "description": first("description"),
        "services": values("services"),
        "service_area": values("service_area"),
        "audience": "; ".join(values("audience_clues")),
        "differentiators": values("differentiators"),
        "offers": values("offers"),
        "goals": [],
        "competitors": [],
        "aliases": [],
        "voice": {"tone": "", "use": [], "avoid": []},
        "style_rules": {"no_dashes": True, "no_semicolons": True, "avoid_ai_words": True, "extra": []},
        "channels": ["email", "instagram", "linkedin"],
        "posts_per_week": {"instagram": 3, "linkedin": 2},
        "email": {"sequence_length": 3},
        "checks": {"claim_check": True},
        "geo_queries": [],
        "sources": {k: [{"value": i["value"], "quote": i["quote"], "url": i["page_url"]} for i in v]
                    for k, v in sourced.items() if v},
        "needs_confirmation": facts["questions_to_ask_client"] + [f"Could not verify {r}" for r in rejected],
    }

    log("Looking up local competitors ...")
    b = brands.Brand(slug=slug, data=profile)
    notes, cited = llm.research(
        b.brief(),
        f"Find 3 to 5 businesses that compete with {name} for the same customers in "
        f"{profile['city'] or 'their area'}. For each, give their website and what they lead with "
        "in their marketing. Only list businesses you found in search results.",
        web=True,
    )
    comps = llm.structured(
        system,
        "Turn these notes into a competitor list. Only include businesses named in the notes, "
        "with the source URL the notes relied on.\n\nNotes:\n" + notes
        + "\n\nURLs cited:\n" + "\n".join(cited),
        COMPETITOR_SCHEMA,
    )
    competitors = [c for c in comps["competitors"] if _norm(c["name"]) in _norm(notes)]
    profile["competitors"] = [c["name"] for c in competitors]

    log("Writing strategy and 30-day calendar ...")
    b = brands.Brand(slug=slug, data=profile)
    plan = llm.structured(
        b.brief(),
        "Write a short marketing strategy for this business (markdown, under 400 words, headed "
        "sections for positioning, channels, and the first 30 days), a 30-day content calendar "
        f"using these channels: {', '.join(profile['channels'])}, and 5 questions a local customer "
        "would ask an AI assistant when looking for this kind of business. Base everything on the "
        "facts in the brief. Where a fact is missing, say what you'd need from the client.",
        PLAN_SCHEMA,
        effort="high",
    )
    profile["geo_queries"] = plan["geo_queries"]

    header = (f"Onboarded from {url} on {date.today()}.\n"
              "Every fact under 'sources' was quoted from the site and checked.\n"
              "Review 'needs_confirmation' with the client, then fill in owner, goals, and voice.")
    brands.save_profile(slug, profile, header)
    _write_docs(brands.load(slug), pages, competitors, plan, rejected)
    log(f"Done. Client saved as {slug}")
    return slug


def _write_docs(b: brands.Brand, pages, competitors, plan, rejected):
    docs = b.folder / "docs"
    docs.mkdir(exist_ok=True)
    d = b.data

    info = [f"# Product information: {b.name}", "",
            "Every line below was quoted from the client's own website. Source page in brackets.", ""]
    for key, items in d.get("sources", {}).items():
        info.append(f"## {key.replace('_', ' ').title()}")
        info += [f"- {i['value']}  \n  \"{i['quote']}\" [{i['url']}]" for i in items]
        info.append("")
    info += ["## Ask the client", *[f"- {q}" for q in d.get("needs_confirmation", [])]]
    (docs / "1_product_info.md").write_text("\n".join(info), encoding="utf-8")

    comp = [f"# Competitors: {b.name}", "", "Found with live web search. Source for each in brackets.", ""]
    comp += [f"## {c['name']}\n- Site: {c['website']}\n- Leads with: {c['what_they_push']}\n- Source: {c['source_url']}\n"
             for c in competitors] or ["No competitors could be confirmed from search results."]
    (docs / "2_competitors.md").write_text("\n".join(comp), encoding="utf-8")

    strategy = ["# Marketing strategy (AI recommendation, review before sharing)", "", plan["strategy_markdown"]]
    (docs / "3_strategy.md").write_text("\n".join(strategy), encoding="utf-8")

    cal = ["# 30-day content calendar (AI recommendation)", "", "| Day | Channel | Idea |", "|---|---|---|"]
    cal += [f"| {c['day']} | {c['channel']} | {c['idea']} |" for c in sorted(plan["calendar"], key=lambda c: c["day"])]
    (docs / "4_content_calendar.md").write_text("\n".join(cal), encoding="utf-8")

    pages_doc = ["# Pages read during onboarding", ""] + [f"- {p['url']} ({p['title']})" for p in pages]
    (docs / "5_pages_read.md").write_text("\n".join(pages_doc), encoding="utf-8")
