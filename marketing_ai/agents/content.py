"""Content agent: email, Instagram, and LinkedIn in one agent.

Each client turns channels on or off with `channels:` in their profile, so there
is one agent to manage instead of one per platform.
"""
from ..brand import Brand
from . import email, instagram, linkedin

CHANNELS = {"email": email.run, "instagram": instagram.run, "linkedin": linkedin.run}


def run(brand: Brand) -> list[dict]:
    drafts = []
    for channel in brand.channels():
        if channel in CHANNELS:
            drafts += CHANNELS[channel](brand)
    return drafts
