"""Email agent: a monthly newsletter plus a follow-up sequence for new leads."""
from .. import llm
from ..brand import Brand, today_line

EMAIL_ITEM = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "preview_text": {"type": "string", "description": "Inbox preview line, under 90 characters."},
        "body": {"type": "string", "description": "Plain text email body with a clear single call to action."},
        "send_timing": {"type": "string", "description": "When to send, e.g. 'day 0' or 'first Tuesday of the month'."},
    },
    "required": ["subject", "preview_text", "body", "send_timing"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "newsletter": EMAIL_ITEM,
        "follow_up_sequence": {"type": "array", "items": EMAIL_ITEM},
    },
    "required": ["newsletter", "follow_up_sequence"],
    "additionalProperties": False,
}


def run(brand: Brand) -> list[dict]:
    cfg = brand.get("email", {})
    steps = cfg.get("sequence_length", 3)
    result = llm.structured(
        brand.brief(),
        today_line() +
        f"Write marketing emails for {brand.name}.\n\n"
        f"1. One newsletter for existing customers. Topic idea: {cfg.get('newsletter_topic', 'a seasonal tip plus the current offer')}. "
        "Useful first, promotional second. Under 200 words.\n"
        f"2. A {steps}-email follow-up sequence for a new lead who {cfg.get('lead_trigger', 'asked for a quote but has not booked')}. "
        "Each email under 120 words, each with a different angle, one clear call to action.\n\n"
        "Do not write an unsubscribe line, sign-off address or footer. Ravenmark adds the unsubscribe link and mailing address to every email automatically. "
        "To greet someone by name, write {first_name} exactly, never a [CONFIRM] blank. Ravenmark swaps in each person's first name.",
        SCHEMA,
    )
    drafts = [{
        "kind": "newsletter", "title": result["newsletter"]["subject"],
        "body": result["newsletter"]["body"],
        "meta": {k: result["newsletter"][k] for k in ("preview_text", "send_timing")},
    }]
    for n, e in enumerate(result["follow_up_sequence"], 1):
        drafts.append({
            "kind": "email_sequence", "title": f"Follow-up {n}: {e['subject']}", "body": e["body"],
            "meta": {"step": n, "preview_text": e["preview_text"], "send_timing": e["send_timing"]},
        })
    return drafts
