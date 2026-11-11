"""GEO score: how ready a business is to be recommended by AI assistants.

Every point in the score comes from something we measured, and the breakdown
says what. We only report AI platforms we actually queried. Platforms we can't
query are shown as "not measured" instead of a made up number.
"""
import re
from urllib.parse import urlparse

from . import llm
from .brand import Brand

ASSISTANT_SYSTEM = (
    "You are a helpful AI assistant. A local customer is asking you for help. Search the web, "
    "then answer the way a good assistant would, naming the specific businesses you'd recommend "
    "and why. Be concise."
)

MENTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "businesses_named": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["index", "businesses_named"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["answers"],
    "additionalProperties": False,
}

MEASURED_PLATFORMS = {"Claude (web search)": "measured"}
UNMEASURED_PLATFORMS = ["ChatGPT", "Perplexity", "Gemini", "Copilot"]


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def _mentioned(brand: Brand, text: str, urls: list[str]) -> bool:
    hay = f" {_norm(text + ' ' + ' '.join(urls))} "
    # Whole words only, so "N.A.I.L." (normalized "n a i l") can't match inside "can a i lead".
    return any(_norm(n) and f" {_norm(n)} " in hay for n in brand.names())


def ask_assistants(brand: Brand) -> list[dict]:
    """Ask each tracked question fresh, with no knowledge of the client, and record the answer."""
    results = []
    for q in brand.get("geo_queries", []):
        answer, urls = llm.research(ASSISTANT_SYSTEM, q, web=True, effort="low")
        results.append({"query": q, "answer": answer, "sources": urls,
                        "mentioned": _mentioned(brand, answer, urls)})
    if not results:
        return results

    listing = "\n\n".join(f"### Answer {i}\n{r['answer']}" for i, r in enumerate(results))
    named = llm.structured(
        "You extract names from text. Only list businesses that are written in the answer.",
        "List every business named in each answer.\n\n" + listing,
        MENTIONS_SCHEMA,
        effort="low",
    )
    for item in named["answers"]:
        if 0 <= item["index"] < len(results):
            r = results[item["index"]]
            r["businesses"] = [b for b in item["businesses_named"] if _norm(b) in _norm(r["answer"])]
    for r in results:
        r.setdefault("businesses", [])
    return results


def _signal(label, points, max_points, measured):
    return {"label": label, "points": round(points, 1), "max": max_points, "measured": measured}


def score(brand: Brand, audit: dict, answers: list[dict]) -> dict:
    has_site = "error" not in audit
    a = audit if has_site else {}
    schema = [t.lower() for t in a.get("schema_types", [])]
    local_schema = any(t in schema for t in ("localbusiness", "organization", "homeandconstructionbusiness",
                                             "hvacbusiness", "plumber", "dentist", "restaurant"))
    fp = a.get("faq_page") or {}
    fp_path = urlparse(fp.get("url", "")).path or "FAQ page"
    if "faqpage" in schema or any("faq" in h.lower() or "question" in h.lower() for h in a.get("h2", [])) \
            or a.get("homepage_questions", 0) >= 3:
        faq, faq_found = True, "on the homepage"
    elif fp.get("found") and (fp.get("questions", 0) >= 3 or fp.get("faq_schema")):
        faq, faq_found = True, f"{fp['questions']} questions on {fp_path}"
    elif fp:
        faq, faq_found = False, f"{fp_path} linked but {'no questions found on it' if fp.get('found') else 'it did not load'}"
    else:
        faq, faq_found = False, "none on the homepage or a linked FAQ page"
    img_ok = a.get("images", 0) == 0 or a.get("images_missing_alt", 0) / max(a.get("images", 1), 1) <= 0.1

    hits = sum(r["mentioned"] for r in answers)
    visibility = [_signal(f"Recommended in {hits} of {len(answers)} tracked AI questions",
                          40 * hits / len(answers) if answers else 0, 40,
                          f"{hits}/{len(answers)} answers" if answers else "no tracked questions")]

    technical = [
        _signal("Business schema on homepage", 8 if local_schema else 0, 8, ", ".join(a.get("schema_types", [])) or "none found"),
        _signal("AI crawlers allowed", 8 if has_site and not a.get("ai_crawlers_blocked") else 0, 8,
                ("blocked: " + ", ".join(a["ai_crawlers_blocked"])) if a.get("ai_crawlers_blocked") else ("allowed" if has_site else "no site")),
        _signal("Sitemap", 5 if a.get("sitemap_found") else 0, 5, "found" if a.get("sitemap_found") else "missing"),
        _signal("llms.txt", 4 if a.get("llms_txt_found") else 0, 4, "found" if a.get("llms_txt_found") else "missing"),
        _signal("HTTPS", 3 if a.get("https") else 0, 3, "yes" if a.get("https") else "no"),
        _signal("robots.txt", 2 if a.get("robots_txt_found") else 0, 2, "found" if a.get("robots_txt_found") else "missing"),
    ]

    title_ok = 10 <= a.get("title_length", 0) <= 60
    meta_ok = 50 <= a.get("meta_description_length", 0) <= 160
    content = [
        _signal("Title and meta description", 3 * title_ok + 3 * meta_ok, 6,
                f"title {a.get('title_length', 0)} chars, meta {a.get('meta_description_length', 0)} chars"),
        _signal("Clear H1 heading", 4 if a.get("h1") else 0, 4, (a.get("h1") or ["none"])[0][:60]),
        _signal("Enough text for AI to quote (500+ words)", min(6, 6 * a.get("word_count", 0) / 500), 6,
                f"{a.get('word_count', 0)} words"),
        _signal("FAQ content", 7 if faq else 0, 7, faq_found),
        _signal("Image alt text", 4 if has_site and img_ok else 0, 4,
                f"{a.get('images_missing_alt', 0)} of {a.get('images', 0)} missing"),
        _signal("Internal links (10+)", min(3, 3 * a.get("internal_links", 0) / 10), 3, f"{a.get('internal_links', 0)} links"),
    ]

    if not has_site:
        for s in technical + content:
            s["measured"] = "no website"

    groups = {"AI visibility": visibility, "Technical setup": technical, "Content readiness": content}
    total = sum(s["points"] for g in groups.values() for s in g)
    return {
        "score": round(total),
        "groups": {name: {"points": round(sum(s["points"] for s in g), 1), "max": sum(s["max"] for s in g),
                          "signals": g} for name, g in groups.items()},
        "platforms": {**MEASURED_PLATFORMS, **{p: "not measured" for p in UNMEASURED_PLATFORMS}},
        # Keep the full answer so anyone can check why a question counted as a hit or a miss.
        "answers": [{k: r.get(k) for k in ("query", "mentioned", "businesses", "sources", "answer")} for r in answers],
        "site": a.get("url", brand.get("website", "")),
    }
