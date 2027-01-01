"""LinkedIn agent: posts in the owner's voice that build local trust and referrals."""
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
                    "angle": {"type": "string", "description": "Short label like 'lesson learned' or 'local partnership'."},
                    "post": {"type": "string"},
                    "image_idea": {"type": "string"},
                    "suggested_day": {"type": "string"},
                },
                "required": ["angle", "post", "image_idea", "suggested_day"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["posts"],
    "additionalProperties": False,
}


def run(brand: Brand) -> list[dict]:
    count = brand.get("posts_per_week", {}).get("linkedin", 2)
    owner = brand.get("owner", "the owner")
    result = llm.structured(
        brand.brief(),
        today_line() +
        f"Write {count} LinkedIn posts for {owner} at {brand.name}, in first person. The audience "
        "is other local business owners, property managers, and people who refer work. Each "
        "post tells one specific story or lesson from running the business, then ties it to "
        "what the business does. Short lines, 80 to 180 words, no hashtag walls (2 or 3 max at "
        "the end), no engagement bait like 'Agree?'. Use [CONFIRM] for any story detail you "
        "would need the owner to supply.",
        SCHEMA,
    )
    return [{
        "kind": "linkedin_post", "title": p["angle"], "body": p["post"],
        "meta": {"image_idea": p["image_idea"], "suggested_day": p["suggested_day"]},
    } for p in result["posts"]]
