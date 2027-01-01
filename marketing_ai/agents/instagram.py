"""Instagram agent: a week of posts with captions, hashtags, and a shot list."""
from .. import llm
from ..brand import Brand, today_line

SCHEMA = {
    "type": "object",
    "properties": {
        "posts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "format": {"type": "string", "enum": ["reel", "carousel", "photo", "story"]},
                    "hook": {"type": "string", "description": "First line or first 2 seconds that stops the scroll."},
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                    "visual": {"type": "string", "description": "What to film or photograph. Real photos of the business, not stock."},
                    "suggested_day": {"type": "string"},
                },
                "required": ["format", "hook", "caption", "hashtags", "visual", "suggested_day"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["posts"],
    "additionalProperties": False,
}


def run(brand: Brand) -> list[dict]:
    count = brand.get("posts_per_week", {}).get("instagram", 3)
    result = llm.structured(
        brand.brief(),
        today_line() +
        f"Plan {count} Instagram posts for {brand.name} for the coming week. Mix formats, lean "
        "on reels. Each post should be something the owner can actually shoot on a phone in "
        "under 15 minutes. Mix helpful tips, behind the scenes, and one post about the current "
        "offer. Captions under 120 words. 5 to 10 hashtags, mostly local and specific, no "
        "generic ones like #love or #instagood.",
        SCHEMA,
    )
    return [{
        "kind": f"instagram_{p['format']}",
        "title": p["hook"],
        "body": f"{p['caption']}\n\n{' '.join('#' + h.lstrip('#') for h in p['hashtags'])}",
        "meta": {"visual": p["visual"], "suggested_day": p["suggested_day"], "format": p["format"]},
    } for p in result["posts"]]
