"""Ads agent: Google search ad and Meta ad copy to test.

Writes copy only. It doesn't touch any ad account. Character limits are
checked here in code, because over-limit ads get rejected by the platforms.
"""
from .. import llm
from ..brand import Brand

GOOGLE_HEADLINE_MAX = 30
GOOGLE_DESCRIPTION_MAX = 90
META_HEADLINE_MAX = 40
META_PRIMARY_RECOMMENDED = 125

SCHEMA = {
    "type": "object",
    "properties": {
        "google_search": {
            "type": "object",
            "properties": {
                "campaign_focus": {"type": "string", "description": "Short label, under 8 words."},
                "reviewer_notes": {"type": "string", "description": "Anything the reviewer must confirm before launch."},
                "headlines": {"type": "array", "items": {"type": "string"}},
                "descriptions": {"type": "array", "items": {"type": "string"}},
                "keyword_ideas": {"type": "array", "items": {"type": "string"}},
                "negative_keywords": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["campaign_focus", "reviewer_notes", "headlines", "descriptions", "keyword_ideas", "negative_keywords"],
            "additionalProperties": False,
        },
        "meta_ads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "angle": {"type": "string"},
                    "primary_text": {"type": "string"},
                    "headline": {"type": "string"},
                    "description": {"type": "string"},
                    "creative_idea": {"type": "string", "description": "Real photo or video of the business to use."},
                },
                "required": ["angle", "primary_text", "headline", "description", "creative_idea"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["google_search", "meta_ads"],
    "additionalProperties": False,
}


def _over(items: list[str], limit: int) -> list[str]:
    return [f"\"{t}\" is {len(t)} chars (max {limit})" for t in items if len(t) > limit]


def run(brand: Brand) -> list[dict]:
    focus = brand.get("ads", {}).get("focus") or (brand.get("offers") or ["their main service"])[0]
    result = llm.structured(
        brand.brief(),
        f"Write ad copy for {brand.name} to test. Focus: {focus}.\n\n"
        f"Google responsive search ad: 15 headlines, each {GOOGLE_HEADLINE_MAX} characters or "
        f"fewer, and 4 descriptions, each {GOOGLE_DESCRIPTION_MAX} characters or fewer. Count "
        "characters carefully. Mix service, location, offer, and call-to-action headlines. Add 10 "
        "keyword ideas a local customer would really type and 5 negative keywords.\n\n"
        f"Meta: 3 ads with different angles. Primary text under {META_PRIMARY_RECOMMENDED} "
        f"characters, headline under {META_HEADLINE_MAX}.\n\n"
        "Only use offers, prices, and claims from the brief. No 'best', '#1', or guarantees.",
        SCHEMA,
    )
    g = result["google_search"]
    google_warnings = _over(g["headlines"], GOOGLE_HEADLINE_MAX) + _over(g["descriptions"], GOOGLE_DESCRIPTION_MAX)
    drafts = [{
        "kind": "google_search_ad",
        "title": f"Google search ad: {g['campaign_focus']}",
        # Lengths are checked in code (limit_warnings), so the body stays paste-ready.
        "body": "Headlines\n" + "\n".join(g["headlines"])
                + "\n\nDescriptions\n" + "\n".join(g["descriptions"])
                + "\n\nKeyword ideas (suggestions, check volume in Google Keyword Planner)\n" + ", ".join(g["keyword_ideas"])
                + "\n\nNegative keywords\n" + ", ".join(g["negative_keywords"]),
        "meta": {"limit_warnings": google_warnings, "reviewer_notes": g["reviewer_notes"].strip()},
    }]
    for ad in result["meta_ads"]:
        warnings = _over([ad["headline"]], META_HEADLINE_MAX) + _over([ad["primary_text"]], META_PRIMARY_RECOMMENDED)
        drafts.append({
            "kind": "meta_ad", "title": f"Meta ad: {ad['angle']}",
            "body": f"{ad['primary_text']}\n\nHeadline: {ad['headline']}\nDescription: {ad['description']}",
            "meta": {"visual": ad["creative_idea"], "limit_warnings": warnings},
        })
    return drafts
