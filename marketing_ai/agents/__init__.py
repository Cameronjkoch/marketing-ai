"""Three agents. Each exposes run(brand) -> list of draft dicts {kind, title, body, meta}."""
from . import ads, content, visibility

AGENTS = {
    "visibility": visibility.run,
    "content": content.run,
    "ads": ads.run,
}
