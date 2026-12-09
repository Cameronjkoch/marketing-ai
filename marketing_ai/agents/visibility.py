"""Visibility agent: SEO + GEO.

SEO: audits the client's homepage with real measurements, then writes fixes.
GEO: asks AI assistants the questions customers ask, checks whether the client
gets recommended, and scores how ready the site is to be cited. Saves a GEO
score snapshot each run so the dashboard can show the trend.
"""
import json

from .. import geo, llm, site_audit
from ..brand import Brand

SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Three or four plain sentences for the business owner."},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                    "problem": {"type": "string"},
                    "evidence": {"type": "string", "description": "The measurement from the audit that shows it."},
                    "fix": {"type": "string"},
                },
                "required": ["priority", "problem", "evidence", "fix"],
                "additionalProperties": False,
            },
        },
        "new_title_tag": {"type": "string"},
        "new_meta_description": {"type": "string"},
        "local_business_schema_jsonld": {"type": "string", "description": "A ready-to-paste JSON-LD script body."},
        "faq": {
            "type": "array",
            "description": "FAQ entries for the site, written to be quoted by AI assistants.",
            "items": {
                "type": "object",
                "properties": {"question": {"type": "string"}, "answer": {"type": "string"}},
                "required": ["question", "answer"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "issues", "new_title_tag", "new_meta_description",
                 "local_business_schema_jsonld", "faq"],
    "additionalProperties": False,
}

ACTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "actions": {
            "type": "array",
            "description": "Concrete steps to get the client recommended, most impactful first.",
            "items": {
                "type": "object",
                "properties": {"action": {"type": "string"}, "based_on": {"type": "string",
                               "description": "Which measured signal or answer this comes from."}},
                "required": ["action", "based_on"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "actions"],
    "additionalProperties": False,
}


def _seo(brand: Brand, facts: dict) -> list[dict]:
    if "error" in facts:
        return [{"kind": "seo_audit", "title": f"SEO audit: {brand.name}", "body": facts["error"],
                 "meta": {"audit": facts}}]

    result = llm.structured(
        brand.brief(),
        "Run a local SEO audit for this client. Base every issue on the measured facts below, "
        "and quote the fact in the evidence field. Do not report problems you can't see in the "
        "facts. Then write a better title tag (under 60 characters), meta description (under "
        "155 characters), LocalBusiness JSON-LD using only facts from the brief (use [CONFIRM] "
        "for anything missing like hours or phone), and 5 FAQ entries that answer what local "
        "customers actually ask, using only facts from the brief.\n\n"
        f"Measured facts from the homepage:\n{json.dumps(facts, indent=2)}",
        SEO_SCHEMA,
        effort="high",
    )
    issues = "\n".join(
        f"[{i['priority'].upper()}] {i['problem']}\n   Evidence: {i['evidence']}\n   Fix: {i['fix']}"
        for i in result["issues"]
    )
    faq = "\n\n".join(f"Q: {f['question']}\nA: {f['answer']}" for f in result["faq"])
    return [
        {"kind": "seo_audit", "title": f"SEO audit: {brand.name}",
         "body": f"{result['summary']}\n\n{issues}", "meta": {"audit": facts}},
        {"kind": "seo_fix", "title": "New title tag and meta description",
         "body": f"Title tag ({len(result['new_title_tag'])} chars):\n{result['new_title_tag']}\n\n"
                 f"Meta description ({len(result['new_meta_description'])} chars):\n{result['new_meta_description']}"},
        {"kind": "seo_fix", "title": "LocalBusiness schema (paste into the site <head>)",
         "body": f'<script type="application/ld+json">\n{result["local_business_schema_jsonld"]}\n</script>'},
        {"kind": "seo_fix", "title": "FAQ section for the website", "body": faq},
    ]


def _geo(brand: Brand, facts: dict) -> list[dict]:
    result = geo.measure(brand, source="agent", audit=facts)

    weak = [s for g in result["groups"].values() for s in g["signals"] if s["points"] < s["max"]]
    plan = llm.structured(
        brand.brief(),
        "Here is a measured GEO report for this client. Write a short summary and the next "
        "actions that would most raise the score. Every action must point to a signal or an "
        "answer below in based_on. Do not suggest anything the data doesn't support.\n\n"
        f"Weak signals:\n{json.dumps(weak, indent=2)}\n\nAI answers:\n{json.dumps(result['answers'], indent=2)}",
        ACTIONS_SCHEMA,
    )

    rows = "\n\n".join(
        f"{'YES' if r['mentioned'] else 'NO '}  {r['query']}  [{r.get('platform') or 'Claude (web search, older checks)'}]\n"
        f"     Recommended instead: {', '.join(r['businesses']) or 'none named'}\n"
        f"     Pages the AI read: {', '.join(r['sources'][:5]) or 'none'}"
        for r in result["answers"]
    )
    actions = "\n".join(f"{n}. {a['action']}\n   (based on: {a['based_on']})"
                        for n, a in enumerate(plan["actions"], 1))
    measured = ", ".join(p for p, v in result["platforms"].items() if v == "measured")
    not_measured = ", ".join(p for p, v in result["platforms"].items() if v == "not measured")
    return [{
        "kind": "geo_report",
        "title": f"GEO score {result['score']}/100",
        "body": f"{plan['summary']}\n\nTested with: {measured}. Not measured: {not_measured}.\n\n"
                f"{rows}\n\nWhat to do next\n{actions}",
        "meta": {"score": result["score"]},
    }]


def run(brand: Brand) -> list[dict]:
    facts = site_audit.audit(brand.get("website", ""))
    return _seo(brand, facts) + _geo(brand, facts)
