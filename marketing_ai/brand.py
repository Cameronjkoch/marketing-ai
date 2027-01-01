"""Client brand profiles: the shared "brain" every agent reads before writing.

A client folder holds:
  profile.yaml   confirmed facts, goals, channels, rules
  voice.md       how the client writes, learned from real samples (optional)
  docs/          context docs written during onboarding
"""
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import yaml

from . import config

def today_line(today: date | None = None) -> str:
    """Today's date for the writers' task, like "Today is Friday, January 1, 2027. ...". Before, no
    writer was told the date, yet the newsletter asks for "a seasonal tip" and the posts are "for the
    coming week", so on Jan 1 a writer could plan Christmas posts or name an old year. It goes in the
    task, not the brief, because the fact check reads the brief as its facts, and the date there would
    back a made-up "since 2027" or "1 year"."""
    t = today or date.today()
    return (f"Today is {t:%A}, {t:%B} {t.day}, {t.year}. Keep seasons, holidays and timing right for "
            "today's date. The date is not a fact about the business.\n\n")


# Punctuation and words that make copy read like AI wrote it.
# Two hyphens are typed in place of an em dash ("fast -- and cheap", "fast--and cheap"), by owners and AI
# writers alike, and passed the check before. A line of three or more ("---", a divider) and an HTML
# comment ("<!--", "-->") aren't dashes in the prose. A spaced hyphen needs a word or mark before it, so an
# indented list item ("  - Repairs") isn't a dash. Before, every nested bullet was flagged "contains a dash".
DASH_RE = re.compile(r"[—–]|(?<=\S) - |(?<![-!])--(?![->])")
DEFAULT_BANNED_WORDS = [
    "leverage", "streamline", "delve", "cutting edge", "cutting-edge", "comprehensive",
    "robust", "seamless", "unlock", "empower", "elevate", "revolutionize", "game changer",
    "game-changer", "in today's world", "landscape", "synergy",
]
# Banned verbs are caught in every form ("leveraging", "streamlined", "unlocks"). Before, only the
# bare word matched, so the forms an AI writer reaches for most passed the style check with no warning.
# A dot typed after the ending ("LLC.") and the professional endings clinics and law firms use
# ("P.C.", "P.A.") count too, or "Lone Star Law, P.C." never matched an answer naming "Lone Star Law".
# Plain "PC" and "PA" only count after a comma, so "Fix My PC" never becomes "Fix My".
# Hosts where many businesses each have a page (a profile, shop or free site). The host alone says nothing
# about which business it is.
SHARED_HOSTS = ("facebook.com", "fb.com", "instagram.com", "tiktok.com", "linkedin.com", "x.com", "twitter.com",
                "youtube.com", "pinterest.com", "threads.net", "yelp.com", "nextdoor.com", "linktr.ee",
                "google.com", "g.page", "etsy.com", "amazon.com", "ebay.com", "houzz.com", "angi.com",
                "thumbtack.com", "bbb.org")
# "P.L.L.C." and "L.P." count with their dots. A bare "LP" doesn't, since it can be part of a name ("Vinyl LP").
LEGAL_END_RE = re.compile(r"(?i)(?:[\s,]+(?:llc|l\.l\.c|inc|incorporated|corp|ltd|pllc|p\.l\.l\.c|llp|l\.l\.p|l\.p|p\.c|p\.a)"
                          r"|\s*,\s*(?:pc|pa))\.?$")
# US states and DC, by name and postal code. "Joe's Pizza - Fort Worth TX" names the town and its state, not
# another way of writing the business, and "Hill Country BBQ - Texas" names only a state.
US_STATES = {"alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
             "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky",
             "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi", "missouri",
             "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york",
             "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island",
             "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont", "virginia", "washington",
             "west virginia", "wisconsin", "wyoming", "district of columbia", "washington dc", "washington d c"}
US_STATE_CODES = set("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm "
                     "ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy dc".split())


def _is_place(k: str, places: set[str]) -> bool:
    """True when a name part (already lowercased to words) is the town, the town with its state
    ("fort worth tx", "fort worth texas") or a state on its own."""
    if k in places or k in US_STATES:
        return True
    words = k.split()
    for n in (1, 2, 3):  # "tx", "texas", "new york", "district of columbia"
        state, town = " ".join(words[-n:]), " ".join(words[:-n])
        if town in places and (state in US_STATES or (n == 1 and state in US_STATE_CODES)):
            return True
    return False


BANNED_VERBS = {"leverage", "streamline", "delve", "unlock", "empower", "elevate", "revolutionize"}
# Curly and modifier apostrophes read as a straight one. AI writers and phones type ’, so before,
# "In today’s world" passed the style check that caught "In today's world".
APOSTROPHES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'"})


def _word_re(word: str) -> str:
    w = word.lower().translate(APOSTROPHES)
    if w in BANNED_VERBS:
        stem, ends = (w[:-1], "(?:e|es|ed|ing)") if w.endswith("e") else (w, "(?:s|ed|ing)?")
        return rf"\b{re.escape(stem)}{ends}\b"
    # Lookarounds instead of \b, so an owner's word that starts or ends with a symbol ("#1", "100%")
    # still matches. \b needs a letter or digit at both edges, so before "We're #1" never matched "#1".
    return rf"(?<!\w){re.escape(w)}(?!\w)"


def _words(items) -> list[str]:
    """An owner's word list from profile.yaml, as clean text. A blank "- " item reads as None and
    "- 100" as a number, which crashed the style check and the brand brief."""
    if isinstance(items, str):
        items = [items]
    return [str(i).strip() for i in (items or []) if i is not None and str(i).strip()]


@dataclass
class Brand:
    slug: str
    data: dict

    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def folder(self) -> Path:
        return config.CLIENTS_DIR / self.slug

    def get(self, key, default=None):
        return self.data.get(key, default)

    def names(self) -> list[str]:
        """Every way the business might be written, for detecting mentions."""
        out = [self.name] + (self.get("aliases") or [])
        # "N.A.I.L. — Neeley AI Leadership Club" is often written as just one of its parts.
        # Never use a place as a name ("Joe's Pizza - Fort Worth" must not match every Fort Worth answer).
        key = lambda s: re.sub(r"\W+", " ", s.lower()).strip()  # noqa: E731
        places = {key(p.split(",")[0]) for p in [self.get("city") or ""] + list(self.get("service_area") or [])} - {""}
        for part in re.split(r"\s+[—–|:-]\s+|[()]", self.name):
            part = part.strip()
            if part != self.name and len(re.sub(r"\W", "", part)) >= 4 and not _is_place(key(part), places):
                out.append(part)
        # AI answers rarely keep a legal ending or the "&" as typed. "Smith Plumbing LLC" is written
        # "Smith Plumbing", and "Smith & Sons" is written "Smith and Sons" (or the other way round).
        # Variants keep at least two words, so "Smith LLC" never matches every "Smith Plumbing".
        # A "+" between two words ("Salt + Light", "Salt+Light") is read like "&", since AI answers write
        # it "Salt and Light". Only between words, so "C++ Academy" stays as typed.
        for n in list(out):
            for v in (LEGAL_END_RE.sub("", n), re.sub(r"\s*&\s*|(?<=\w)\s*\+\s*(?=\w)", " and ", n),
                      re.sub(r"(?i)\band\b", "&", n)):
                v = LEGAL_END_RE.sub("", v).strip()
                if v not in out and len(key(v).split()) >= 2 and not _is_place(key(v), places):
                    out.append(v)
        # AI answers write "Co." and "Company" either way ("Tarpon Sponge Company" is written "Tarpon Sponge
        # Co.", "Joe's Coffee Co." is written "Joe's Coffee Company"). Only when two words come before it and
        # none names the town, so a generic "Coffee Co." can't match every "coffee company" in an answer.
        for n in list(out):
            m = re.match(r"(?i)^(.*?)[\s,]+(co\.?|company)$", n.strip())
            if not m or len(key(m.group(1)).split()) < 2 or any(f" {p} " in f" {key(m.group(1))} " for p in places):
                continue
            v = f"{m.group(1)} {'Co.' if m.group(2).lower() == 'company' else 'Company'}"
            if v not in out:
                out.append(v)
        # AI answers often drop a leading "The" ("The Swiss Clock" is written "Swiss Clock"). Only when
        # two words are left, so "The Kitchen" never matches every answer saying "kitchen", and never when
        # what is left names the town, so "The Denver Dentist" can't match "a Denver dentist" in an answer.
        for n in list(out):
            v = re.sub(r"(?i)^the\s+", "", n).strip()
            if v != n and v not in out and len(key(v).split()) >= 2 and \
                    not any(f" {p} " in f" {key(v)} " for p in places):
                out.append(v)
        # Read the host only, so an address typed with a tracking tag, a #section or a port
        # ("joesac.com?fbclid=..", "joesac.com:443") still matches AI citing joesac.com.
        site = (self.get("website") or "").strip()
        try:
            parsed = urlparse(site if "://" in site else "https://" + site)
            host = (parsed.hostname or "") if site else ""
        except ValueError:  # "joe[s.com" reads as a broken IPv6 address
            parsed, host = None, ""
        domain = re.sub(r"^www\.", "", host.rstrip("."))
        shared = next((h for h in SHARED_HOSTS if domain == h or domain.endswith("." + h)), None)
        if shared:
            # A Facebook page, Google Site or Linktree: the host is everyone's, only the page path is
            # theirs. Before, "facebook.com" alone counted, so any answer citing Facebook read as a mention.
            path = (parsed.path if parsed else "").strip("/")
            if path:
                base = shared if domain.split(".")[0] in ("m", "mobile") else domain
                out.append(f"{base}/{path}")
        elif domain:
            out.append(domain)
        return [n for n in out if n]

    def voice(self) -> str:
        path = self.folder / "voice.md"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def channels(self) -> list[str]:
        return self.get("channels", ["email", "instagram", "linkedin"])

    def brief(self) -> str:
        """The brand brief, used as the system prompt for every agent."""
        d = self.data
        voice = d.get("voice", {})
        rules = d.get("style_rules", {})
        lines = [
            "You are part of a small marketing team run by Ravenmark, "
            "a Fort Worth AI marketing service. You write marketing for one local business at a time. "
            "Everything you write is a draft that a human reviews before it is published.",
            "",
            f"# Client: {d['name']}",
            f"Owner: {d.get('owner') or 'unknown'}",
            f"Industry: {d.get('industry', '')}",
            f"Location: {d.get('city', '')}",
            f"Website: {d.get('website') or 'none yet'}",
            f"Phone: {d.get('phone') or 'unknown'}",
            f"Hours: {d.get('hours') or 'unknown'}",
            f"What they do: {d.get('description', '')}",
            f"Services: {', '.join(d.get('services', []))}",
            f"Service area: {', '.join(d.get('service_area', []))}",
            f"Ideal customer: {d.get('audience', '')}",
            f"What makes them different: {', '.join(d.get('differentiators', []))}",
            f"Current offers: {', '.join(d.get('offers', [])) or 'none'}",
            f"Marketing goals: {', '.join(d.get('goals', []))}",
            f"Competitors: {', '.join(d.get('competitors', [])) or 'unknown'}",
            "",
            "# Voice",
            f"Tone: {voice.get('tone', 'friendly and plain spoken')}",
            f"Phrases they like: {', '.join(_words(voice.get('use'))) or 'none given'}",
            f"Never say: {', '.join(_words(voice.get('avoid'))) or 'nothing extra'}",
        ]
        confirmed = {q: a for q, a in (d.get("owner_answers") or {}).items() if str(a).strip()}
        if confirmed:
            lines += ["", "# Facts the owner confirmed (use these instead of writing [CONFIRM: ...] for them)"]
            lines += [f"{q}: {a}" for q, a in confirmed.items()]
        learned = self.voice()
        if learned:
            lines += ["", "# How they actually write (learned from their real posts and emails)", learned]
        lines += [
            "",
            "# Hard rules",
            "The facts above are the only facts you know about this business. Anything not "
            "listed is unknown. Never invent reviews, awards, prices, discounts, hours, years "
            "in business, certifications, response times, guarantees, or customer names. If you "
            "need a fact you don't have, write [CONFIRM: what you need] so the reviewer fills it in.",
            "No fake testimonials and no made up statistics. Never claim to be the best, #1, or "
            "cheapest.",
            "Write for real local customers, not for search engines or other marketers.",
        ]
        if rules.get("no_dashes", True):
            lines.append("Do not use em dashes or en dashes. Use a comma or a period instead.")
        if rules.get("no_semicolons", True):
            lines.append("Do not use semicolons.")
        if rules.get("avoid_ai_words", True):
            lines.append(f"Never use these words: {', '.join(self.banned_words())}.")
        for extra in rules.get("extra", []):
            lines.append(extra)
        return "\n".join(lines)

    def banned_words(self) -> list[str]:
        # A default word the business itself uses is its own word, not AI filler. "Elevate Dental" got
        # "banned words: elevate" on every draft that named it, and the writers were told never to use it.
        # A landscaper's "Landscape design" service was flagged the same way. The owner's avoid list always counts.
        d = self.data
        own = " ".join(_words([d.get("name"), d.get("industry"), d.get("description")])
                       + _words(d.get("aliases")) + _words(d.get("services"))).lower().translate(APOSTROPHES)
        defaults = [w for w in DEFAULT_BANNED_WORDS if not (own and re.search(_word_re(w), own))]
        return defaults + _words((self.get("voice") or {}).get("avoid"))

    def lint(self, text: str) -> list[str]:
        """Deterministic style check so the reviewer sees rule breaks at a glance."""
        rules = self.get("style_rules", {})
        warnings = []
        lower = text.lower().translate(APOSTROPHES)
        if rules.get("no_dashes", True) and DASH_RE.search(text):
            warnings.append("contains a dash")
        if rules.get("no_semicolons", True) and ";" in text:
            warnings.append("contains a semicolon")
        if rules.get("avoid_ai_words", True):
            hits = [w for w in self.banned_words() if re.search(_word_re(w), lower)]
            if hits:
                warnings.append("banned words: " + ", ".join(hits))
        if re.search(r"\[confirm(?![a-z])", lower):
            warnings.append("has [CONFIRM] placeholders to fill in")
        return warnings

    def docs(self) -> dict[str, str]:
        folder = self.folder / "docs"
        return {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.md"))} if folder.exists() else {}


def list_clients() -> list[str]:
    return sorted(p.parent.name for p in config.CLIENTS_DIR.glob("*/profile.yaml")
                  if not p.parent.name.startswith("_"))


def load(slug: str) -> Brand:
    path = config.CLIENTS_DIR / slug / "profile.yaml"
    if not path.exists():
        raise FileNotFoundError(f"No profile at {path}. Copy clients/_template or use Onboard.")
    with open(path, encoding="utf-8") as f:
        return Brand(slug=slug, data=yaml.safe_load(f))


def save_profile(slug: str, data: dict, header: str = "") -> Path:
    folder = config.CLIENTS_DIR / slug
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "profile.yaml"
    with open(path, "w", encoding="utf-8") as f:
        if header:
            f.write("".join(f"# {line}\n" for line in header.splitlines()) + "\n")
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=100)
    return path
