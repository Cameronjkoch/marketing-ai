"""Accuracy checks that run on every draft before a human sees it.

1. Number check (free, deterministic): every price, percent, year, or count in a
   draft must appear somewhere in the client's facts. Anything else is flagged.
2. Claim check (one AI call per agent run): a second pass reads each draft
   against the fact sheet and lists any claim about the business it can't back up,
   plus risky wording like guarantees or "#1".
"""
import re
from datetime import date
from decimal import Decimal

from . import llm
from .brand import Brand

# An ordinal (1st, 2nd, 25th, 42nd) is read as its number. Before, a digit glued to "th" had no word
# break after it, so "our 30th year" was never checked and a site's "25th anniversary" didn't back "25 years".
# Short amounts are read as the full number: 10K is 10000, $1.5M is 1500000, $2B is 2000000000. Before,
# "10K happy customers" was never read and "$2M in repairs" was read as $2, so both passed with no warning,
# and "$1.5M" was flagged as "$1.5" even when the site said $1,500,000. M and B count only after a $,
# since 10m is more often minutes or meters.
# A number with other letters glued on ("10x", "20yrs", "30min") is read as its number. Before, it
# wasn't read at all, so a made-up "10x more calls" or "Over 20yrs experience" passed with no warning.
# A scale word after a number is read the same way: "$2 million" is 2000000 and "3 thousand" is 3000.
# Before, "$2 million in repairs" was read as $2, a harmless 2, so a made-up amount passed with no
# warning, and a right "$1.5 million" was flagged as "$1.5" even when the site said $1,500,000.
NUMBER_RE = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:thousand|million|billion)\b|(?:k|mm|m|bn|b)\b)?"
                       r"|\d+(?:\.\d+)?\s?%"
                       r"|\b\d[\d,]*(?:\.\d+)?(?:\s?(?:thousand|million|billion)\b|(?:st|nd|rd|th|k)\b|(?=[a-z])|\b)",
                       re.IGNORECASE)
ORDINAL_RE = re.compile(r"(?<=\d)(?:st|nd|rd|th)$", re.IGNORECASE)
SCALE_RE = re.compile(r"(?<=\d)(k|mm|m|bn|b|thousand|million|billion)$", re.IGNORECASE)
SCALES = {"k": 10**3, "m": 10**6, "mm": 10**6, "b": 10**9, "bn": 10**9,
          "thousand": 10**3, "million": 10**6, "billion": 10**9}
# US phone numbers in any common spelling: 817-555-1234, (817) 555-1234, 817.555.1234, 817 555 1234.
PHONE_RE = re.compile(r"(?<![\d.\-])(?:\+?\b1[\s.\-]?)?\(?\b\d{3}\)?[\s.\-]?\d{3}[\s.\-]\d{4}\b(?![.\-]\d)")
# A phone extension right after the number ("x12", "x 12", "ext. 12", "Ext12", "extension 12") is read as its
# number. Before, a site's "817-555-1234 x12" left the 12 unread (x12 has no word break before the digits), so a
# draft's right "ext. 12" got a false "numbers not in the facts" warning, and a draft's made-up "x12" passed.
PHONE_EXT_RE = re.compile(r"(?P<phone>" + PHONE_RE.pattern + r")(?:\s*,?\s*(?P<ext>(?:x|ext\.?|extension)\s?(?P<extnum>\d{1,6}))\b)?",
                          re.IGNORECASE)
# Clock times: 8am, 8 a.m., 8:00 AM, 8:30pm, and bare 8:00 or 18:00.
TIME_RE = re.compile(
    r"(?<![\d:.,$])\b(\d{1,2})(?::([0-5]\d))?\s?([ap])\.?\s?m\b\.?"
    r"|(?<![\d:.,$])\b(\d{1,2}):([0-5]\d)\b(?![:\d])",
    re.IGNORECASE,
)
# The word between the two ends of an hours range. "Hours 9 until 5", "Open 9 till 5", "Sat 8 'til noon" and
# "Mon-Fri 8 through 5" are as common on small business sites as "9-5" or "9 to 5". Before, only a dash or
# "to" counted, so a site saying "9 until 5" was read as the plain numbers 9 and 5, it didn't back a
# draft's "9am to 5pm" and the owner's own hours got a false "numbers not in the facts" warning.
RANGE_TO = r"(?:-|–|—|to|until|till|['’]?til|through|thru)"
# The start of an hours range that puts am or pm on the end only: the 8 in "8-5pm", "8 to 5 p.m.", "8:30–5pm".
# A range that ends at noon or midnight counts too: the 9 in "Sat 9-noon" or "9 to noon". Before, that 9 was
# read as the plain number 9, so a site saying "Saturday 9 to noon" didn't back a draft's "9am" and the
# owner's own hours got a false "numbers not in the facts" warning.
RANGE_START_RE = re.compile(
    r"(?<![\d:.,$])\b(\d{1,2})(?::([0-5]\d))?(?=\s?" + RANGE_TO + r"\s?"
    r"(?:\d{1,2}(?::[0-5]\d)?\s?[ap]\.?\s?m\b|(?:noon|midday|midnight)\b))",
    re.IGNORECASE,
)
# Hours written the short way, with a or p on each end: "M-F 8a-5p", "Sat 9:30a - 2p", "7A-6P". Before, "8a"
# and "5p" were read as the plain numbers 8 and 5, so a draft with the owner's own hours ("8am-5pm") got a
# false "numbers not in the facts" warning. Only a range counts, so "Suite 8A" or "Route 9A" stays a number.
# A dot after the a or p ("8a.-5p.", "9:30a. - 2p.") is allowed too. Before, the dot stopped the match.
SHORT_AMPM_RANGE_RE = re.compile(
    r"(?<![\d:.,$])\b(\d{1,2})(?::([0-5]\d))?\s?([ap])(?:(\.?\s?m\b\.?)|\b\.?)"
    r"\s?" + RANGE_TO + r"\s?(\d{1,2})(?::([0-5]\d))?\s?([ap])(?:(\.?\s?m\b\.?)|\b\.?)",
    re.IGNORECASE,
)
# Hours that start at noon and end on a bare hour: "Sun noon-6", "Sat noon to 4", "midday until 5:30". The end
# can only be afternoon, so it reads as pm. Before, the 6 in "noon-6" was read as the plain number 6, so a site
# saying "Sunday noon-6" didn't back a draft's "12pm to 6pm" and the owner got a false "numbers not in the
# facts: 6pm" warning (and a draft's "noon to 6" was flagged against the site's "12pm-6pm").
NOON_RANGE_RE = re.compile(
    r"\b(?:noon|midday)\s?" + RANGE_TO + r"\s?(\d{1,2})(?::([0-5]\d))?\b"
    r"(?![:\d]|[.,]\d|\s?[ap]\.?\s?m\b|\s?%|\s?[-/–]\s?\d)",
    re.IGNORECASE,
)
# "12 noon" and "12 midnight" (also "12:00 noon") are one clock time, 12pm and 12am. Before, the 12 was read as
# the plain number 12, so a draft's "Open until 12 noon" was flagged even when the site said 12pm, and a site
# saying "Saturday 9 to 12 noon" didn't back a draft's "9am" (the 9 wasn't seen as the start of a range).
TWELVE_CLOCK_WORD_RE = re.compile(r"(?<![\d:.,$])\b12(?::00)?\s?(noon|midday|midnight)\b", re.IGNORECASE)
# Business hours written with no am or pm at all: "Mon-Fri 8-5", "Sat 10 to 2", "7:30-4:30". The end
# hour is smaller than the start, which a count range ("2-10 people") never is, so the start reads as
# morning (noon for 12) and the end as afternoon. Before, "8-5" was read as the plain numbers 8 and 5, so
# a site saying "Mon-Fri 8-5" didn't back a draft's "8am to 5pm" and the owner's own hours got a false
# "numbers not in the facts" warning (and a draft's "8-5" wasn't backed by the site's "8am-5pm").
# The same hour on both ends ("Open daily 9-9", "7 to 7") is morning to evening too. Before, it was read
# as the plain number 9, so a site saying "Open 9-9" didn't back a draft's "9am-9pm" (and the other way).
HOURS_RANGE_RE = re.compile(
    r"(?<![\d:.,$/\-])\b(\d{1,2})(?::([0-5]\d))?\s?" + RANGE_TO + r"\s?(\d{1,2})(?::([0-5]\d))?\b"
    r"(?![:\d]|[.,]\d|\s?[ap]\.?\s?m\b|\s?%|\s?[-/–]\s?\d)",
    re.IGNORECASE,
)
# A year written short with an apostrophe after a year word ("since '98", "Est. '05", "founded in ’12") or as a
# decade ("the '90s") is read as the full year. Before, "since '98" was read as the plain number 98, so it got a
# false "numbers not in the facts" warning when the site said "since 1998", and a site's "Est. '98" didn't back
# a draft's "since 1998". Only after a year word or as a decade, so a quoted "'25 years'" stays 25.
SHORT_YEAR_RE = re.compile(
    r"(?:\b(?:since|in|est|est\.|established|founded|opened|started|from|circa|class of)\s+(?:the\s+)?)['’](\d{2})\b(?!['’])"
    r"|(?<![\w'’])['’](\d0)s\b",
    re.IGNORECASE,
)


GLUED_BY_RE = re.compile(r"(?<=\d)[x×](?=\d)", re.IGNORECASE)
# A whole number with a half or a quarter ("4½ stars", "3 ½ hours", "3 1/2 hours", "2¾ inches", "1 1/4 miles") is
# read as one decimal number, 4.5, 3.5, 2.75 and 1.25, on both sides. Before, "4½" wasn't read at all (the ½ glued
# on hid the 4), so a made-up "Rated 4½ stars" passed with no warning, and a site's "3 1/2 hours" was read as 3, 1
# and 2, so it didn't back a draft's "3.5 hours". Only halves and quarters after a whole number count, so "24/7"
# and dates like "12/25" are read as before.
FRACTIONS = {"½": "0.5", "¼": "0.25", "¾": "0.75", "1/2": "0.5", "1/4": "0.25", "3/4": "0.75"}
MIXED_FRACTION_RE = re.compile(r"(?<![\d.,/$])\b(\d{1,4})(?:\s?([½¼¾])|\s(1/2|1/4|3/4))(?![\d/])")


def _full_year(yy: str) -> str:
    """"1998" for "98" and "2005" for "05". A two-digit year after this year's is read as last century."""
    y = int(yy)
    return str(2000 + y if y <= date.today().year % 100 else 1900 + y)


# Numbers that are almost never a factual claim on their own.
HARMLESS = {"0", "1", "2", "3", "4", "5"}
# A small number written as a price or a percent ("$5 off", "only $3", "5% off") is a claim, not filler.
# Before, it counted as harmless, so a draft's "Save $5" passed when the site said "$50 off".
PRICE_OR_PERCENT_RE = re.compile(r"[$%]")


def _harmless(written: str, n: str) -> bool:
    return n in HARMLESS and not PRICE_OR_PERCENT_RE.search(written)
# Reports for the reviewer, not copy that gets published.
INTERNAL_KINDS = ("seo_audit", "geo_report")

CLAIM_SCHEMA = {
    "type": "object",
    "properties": {
        "drafts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "unsupported_claims": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "quote": {"type": "string", "description": "Exact words from the draft."},
                                "problem": {"type": "string"},
                            },
                            "required": ["quote", "problem"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["index", "unsupported_claims"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["drafts"],
    "additionalProperties": False,
}


def _norm_number(n: str) -> str:
    n = ORDINAL_RE.sub("", re.sub(r"[\s,$%]", "", n))
    scale = SCALE_RE.search(n)
    if scale:
        whole = Decimal(n[:scale.start()]) * SCALES[scale.group(1).lower()]
        n = format(whole.normalize(), "f")
    # $89.00 and $89, or 10.0% and 10%, are the same number. Without this a draft that
    # wrote the price the short way got a false "numbers not in the facts" warning.
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def _time_key(m: re.Match) -> str:
    """"8:00a", "6:00p", or "8:00" when the text gives no am or pm. 18:00 counts as 6:00p."""
    hour, minute, half = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), "")
    h = int(hour)
    half = half.lower()
    if not half and 13 <= h <= 23:
        h, half = h - 12, "p"
    return f"t{h}:{minute or '00'}{half}"


def _range_start_key(m: re.Match) -> str:
    """"t8:00" for the 8 in "8-5pm". No am or pm, since the range doesn't say ("1-5pm" starts after noon)."""
    h = int(m.group(1))
    return f"t{h - 12 if 13 <= h <= 23 else h}:{m.group(2) or '00'}{'p' if 13 <= h <= 23 else ''}"


def _hours_range_keys(m: re.Match) -> list[str] | None:
    """["t8:00a", "t5:00p"] for "8-5" and ["t9:00a", "t9:00p"] for "9-9", or None when the end is later
    than the start (a count like "2-10", not clock hours)."""
    start, end = int(m.group(1)), int(m.group(3))
    same = start == end and 1 <= start <= 11 and m.group(2) == m.group(4)
    if not (1 <= end < start <= 12 or same):
        return None
    return [f"t{start}:{m.group(2) or '00'}{'p' if start == 12 else 'a'}", f"t{end}:{m.group(4) or '00'}p"]


def _time_ok(key: str, known: set[str]) -> bool:
    """A time with am or pm is backed by the same time on the site, or by that clock time
    with no am or pm. A time with no am or pm is backed by that clock time either way."""
    bare = key.rstrip("ap")
    if key != bare:
        return key in known or bare in known
    return bare in known or bare + "a" in known or bare + "p" in known


def _numbers(text: str) -> list[tuple[str, str]]:
    """(as written, normalized) for each number. A phone number counts as one number, its
    digits, so the site's 817.555.1234 and a draft's (817) 555-1234 match. Before, the parts
    were checked one by one and the owner's own phone was flagged as numbers not in the facts."""
    out = []

    def phone(m: re.Match) -> str:
        out.append((m.group("phone").strip(), re.sub(r"\D", "", m.group("phone"))[-10:]))
        if m.group("ext"):
            out.append((m.group("ext"), _norm_number(m.group("extnum"))))
        return " "
    rest = PHONE_EXT_RE.sub(phone, text)

    def mixed_fraction(m: re.Match) -> str:
        value = Decimal(m.group(1)) + Decimal(FRACTIONS[m.group(2) or m.group(3)])
        out.append((m.group(0).strip(), _norm_number(str(value))))
        return " "
    rest = MIXED_FRACTION_RE.sub(mixed_fraction, rest)

    def short_range(m: re.Match) -> str:
        # "8am-5pm" with am or pm on both ends is left to TIME_RE, which reports each time on its own.
        if m.group(4) and m.group(8) or not (1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(5)) <= 12):
            return m.group(0)
        out.extend((m.group(0).strip(), f"t{int(h)}:{mins or '00'}{half.lower()}")
                   for h, mins, half in (m.group(1, 2, 3), m.group(5, 6, 7)))
        return " "
    rest = SHORT_AMPM_RANGE_RE.sub(short_range, rest)

    def twelve(m: re.Match) -> str:
        # Left as the bare word, so "9 to 12 noon" and "12 noon to 6" read like "9 to noon" and "noon to 6".
        out.append((m.group(0).strip(), CLOCK_WORDS[m.group(1).lower()]))
        return m.group(1)
    rest = TWELVE_CLOCK_WORD_RE.sub(twelve, rest)
    # The start of a range like "8-5pm" counts as a clock time with no am or pm, so the site's 8am backs
    # it (and the site's "8-5pm" backs a draft's 8am). Before, it was read as the plain number 8 and the
    # owner's own hours were flagged as numbers not in the facts.
    out += [(m.group(0).strip(), _range_start_key(m)) for m in RANGE_START_RE.finditer(rest)]
    rest = RANGE_START_RE.sub(" ", rest)

    def noon_range(m: re.Match) -> str:
        if not 1 <= int(m.group(1)) <= 11:
            return m.group(0)
        out.append((m.group(0).strip(), f"t{int(m.group(1))}:{m.group(2) or '00'}p"))
        return " "
    rest = NOON_RANGE_RE.sub(noon_range, rest)

    def hours(m: re.Match) -> str:
        keys = _hours_range_keys(m)
        if not keys:
            return m.group(0)
        out.extend((m.group(0).strip(), k) for k in keys)
        return " "
    rest = HOURS_RANGE_RE.sub(hours, rest)
    # A clock time counts as one time. Before, "8am" wasn't read at all (so wrong hours
    # passed) and "8:00" was read as 8 and 00 (so right hours were flagged).
    out += [(m.group(0).strip(), _time_key(m)) for m in TIME_RE.finditer(rest)]
    rest = TIME_RE.sub(" ", rest)

    def short_year(m: re.Match) -> str:
        yy = m.group(1) or m.group(2)
        out.append((m.group(0)[m.group(0).find(yy) - 1:].strip(), _full_year(yy)))
        return m.group(0)[:m.group(0).find(yy) - 1] + " "
    rest = SHORT_YEAR_RE.sub(short_year, rest)
    # A size written with a glued x between two numbers ("5x7 prints", "8X10", "4×6") reads both numbers,
    # the same as "5 x 7". Before, the number after the x was never read (no word break before it), so a
    # draft's right "5 x 7 prints" got a false "numbers not in the facts: 7" when the site said "5x7", and a
    # draft's made-up "9x12" was checked for the 9 only.
    rest = GLUED_BY_RE.sub(" x ", rest)
    return out + [(m, _norm_number(m)) for m in NUMBER_RE.findall(rest)]


_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
         "sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
WORD_NUMBERS = {w: i for i, w in enumerate(_UNITS)} | {w: 20 + 10 * i for i, w in enumerate(_TENS)} \
    | {"hundred": 100, "thousand": 1000, "million": 10**6, "billion": 10**9}
# Ordinal words ("fourth generation", "our thirtieth year", "twenty-fifth anniversary") are read as their
# number. Before, only "4th" in digits was read, so a made-up "sixth generation family business" passed
# the number check with no warning, and a site's "third generation" didn't back a draft's "3rd generation".
_ORD_UNITS = ("zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
              "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth").split()
_ORD_TENS = "twentieth thirtieth fortieth fiftieth sixtieth seventieth eightieth ninetieth".split()
WORD_NUMBERS |= {w: i for i, w in enumerate(_ORD_UNITS) if i} | {w: 20 + 10 * i for i, w in enumerate(_ORD_TENS)}
WORD_NUMBER_RE = re.compile(r"\b(%s)(?:[\s-](%s))?\b" % ("|".join(_TENS), "|".join(_UNITS[1:10] + _ORD_UNITS[1:10]))
                            + r"|\b(%s)\b" % "|".join(WORD_NUMBERS), re.IGNORECASE)
# A run of number words with a scale word in it ("two hundred", "fifteen hundred", "two hundred and fifty",
# "three thousand"). Before, "two hundred" was read as 2 and 100, never 200, so a site saying "Over two
# hundred five-star reviews" didn't back a draft's "200 reviews" and the owner got a false warning.
_SCALE_WORDS = {"hundred", "thousand", "million", "billion"}
_NUM_WORD = r"(?:%s|hundred|thousand|million|billion)" % "|".join(_TENS + _UNITS)
_BIG = {"thousand": 10**3, "million": 10**6, "billion": 10**9}
# A number word glued to "star" ("five-star", "five star") is a rating, not the end of the run. Before, a draft's
# "Over two hundred five-star reviews" was read as 205, so it got a false "numbers not in the facts" warning
# even when the site said "200 five-star reviews", and a made-up "three hundred five-star reviews" was checked
# as 305 instead of 300.
NUMBER_RUN_RE = re.compile(r"\b%s(?:(?:[\s-]+|\s+and\s+)%s(?![\s-]?stars?\b))+\b" % (_NUM_WORD, _NUM_WORD),
                           re.IGNORECASE)


def _run_values(run: str) -> set[int]:
    """{200} for "two hundred", {1500} for "fifteen hundred", {3000, 3200, 3250} for "three thousand two
    hundred fifty". The value at each scale word counts too, so "two hundred five-star reviews" backs 200."""
    total = current = 0
    out = set()
    for w in re.findall(r"[a-z]+", run.lower()):
        if w == "and":
            continue
        if w == "hundred":
            current = (current or 1) * 100
            out.add(total + current)
        elif w in _BIG:
            total += (current or 1) * _BIG[w]
            current = 0
            out.add(total)
        else:
            current += WORD_NUMBERS[w]
    return out | {total + current}


def _run_total(run: str) -> int:
    """The whole value of a run of number words: 250 for "two hundred and fifty", 1500 for "fifteen hundred"."""
    total = current = 0
    for w in re.findall(r"[a-z]+", run.lower()):
        if w == "and":
            continue
        if w == "hundred":
            current = (current or 1) * 100
        elif w in _BIG:
            total += (current or 1) * _BIG[w]
            current = 0
        else:
            current += WORD_NUMBERS[w]
    return total + current


# "half a million" and "half a billion" are read as 500000 and 500000000, on both sides. And "a million" or
# "a billion" on its own is read as 1000000 or 1000000000. Before, "million" and "billion" were only read after
# another number ("two million"), so a made-up "Over a million gallons pumped" or "Half a million customers
# served" passed the number check with no warning, while "Over a thousand jobs" was flagged.
HALF_SCALE_RE = re.compile(r"\bhalf[\s-]+a[\s-]+(million|billion)\b", re.IGNORECASE)
IDIOM_RE = re.compile(r"\b(?:thanks|thank\s+you)\s+a\s+(?:million|billion)\b|\bone\s+in\s+a\s+(?:million|billion)\b",
                      re.IGNORECASE)


def _half_scales(text: str) -> list[tuple[str, str]]:
    return [(m.group(0), str(_BIG[m.group(1).lower()] // 2)) for m in HALF_SCALE_RE.finditer(text)]


def _draft_word_numbers(text: str) -> list[tuple[str, str]]:
    """(as written, value) for each number a draft spells out: "thirty years" gives ("thirty", "30"),
    "two hundred reviews" gives ("two hundred", "200"). Before, a draft's numbers were only read in
    digits, so a made-up "Over thirty years" or "fifteen percent off" passed the number check with no
    warning while the same claim written "30 years" or "15%" was flagged."""
    # A scale word after digits ("2 thousand", "$1.5 million") belongs to that number, read with the digits.
    text = re.sub(r"(?<=\d)(\s?)(hundred|thousand|million|billion)\b",
                  lambda m: m.group(1) + " " * len(m.group(2)), text, flags=re.IGNORECASE)
    # "thanks a million" and "one in a million" are figures of speech, not claims.
    text = IDIOM_RE.sub(lambda m: " " * len(m.group(0)), text)
    out, taken = _half_scales(text), [m.span() for m in HALF_SCALE_RE.finditer(text)]
    for m in NUMBER_RUN_RE.finditer(text):
        if set(re.findall(r"[a-z]+", m.group(0).lower())) & _SCALE_WORDS:
            out.append((m.group(0), str(_run_total(m.group(0)))))
            taken.append(m.span())
    for m in WORD_NUMBER_RE.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        if m.group(1):
            value = WORD_NUMBERS[m.group(1).lower()] + (WORD_NUMBERS[m.group(2).lower()] if m.group(2) else 0)
        else:
            value = WORD_NUMBERS[m.group(3).lower()]
        out.append((m.group(0), str(value)))
    return out


# "a dozen", "two dozen", "3 dozen" and "half a dozen" are read as 12, 24, 36 and 6, on both sides. Before, "dozen"
# wasn't read at all, so a made-up "two dozen 5-star reviews" or "a dozen trucks" passed the number check with
# no warning, and a site's "a dozen years" didn't back a draft's "12 years". "dozens" (no set number) is skipped.
# A "baker's dozen" is 13.
DOZEN_RE = re.compile(r"\b(?:(half)(?:\s+a)?[\s-]+|(baker['’]?s)\s+|(\d{1,3}|[a-z]+)[\s-]+)?dozen\b(?!s)",
                      re.IGNORECASE)


def _dozens(text: str) -> list[tuple[str, str]]:
    """(as written, value) for each dozen: ("two dozen", "24"), ("a dozen", "12"), ("half a dozen", "6"),
    ("baker's dozen", "13")."""
    out = []
    for m in DOZEN_RE.finditer(text):
        count = (m.group(3) or "").lower()
        if m.group(1):
            value = 6
        elif m.group(2):
            value = 13
        elif count.isdigit():
            value = int(count) * 12
        elif count in WORD_NUMBERS and 1 <= WORD_NUMBERS[count] < 100:
            value = WORD_NUMBERS[count] * 12
        else:
            value = 12
        out.append((m.group(0).strip(), str(value)))
    return out


# "two decades", "3 decades" and "three-decades" are read as 20 and 30 years, on both sides. Before, "decades"
# wasn't read at all, so a made-up "Over two decades of experience" (a common AI line) passed the number check
# with no warning, and a site's "two decades in business" didn't back a draft's "20 years". Only a counted
# plural is read. "for decades" has no set number, and "a decade" or "the past decade" often names a stretch
# of time rather than a claim, so those are left alone to avoid false warnings.
DECADE_RE = re.compile(r"\b(\d{1,2}|[a-z]+)[\s-]+decades\b", re.IGNORECASE)


def _decades(text: str) -> list[tuple[str, str]]:
    """(as written, value) for each counted decade: ("two decades", "20"), ("3 decades", "30")."""
    out = []
    for m in DECADE_RE.finditer(text):
        count = m.group(1).lower()
        if count.isdigit():
            value = int(count) * 10
        elif count in WORD_NUMBERS and 2 <= WORD_NUMBERS[count] < 20:
            value = WORD_NUMBERS[count] * 10
        else:
            continue  # "many decades", "several decades": no set number
        out.append((m.group(0).strip(), str(value)))
    return out

# "half a century", "a quarter century" (also "quarter-century" and "a quarter of a century"), "over a century" and
# "two centuries" are read as 50, 25, 100 and 200 years, on both sides. Before, "century" wasn't read at all, so a
# made-up "Over half a century of service" or "Serving Denver for over a century" passed the number check with no
# warning, and a site's "half a century in business" didn't back a draft's "50 years". A lone "a century" counts
# only after over, more than, nearly, almost, about or for, so "the past century" or "the 19th century" are left
# alone to avoid false warnings.
CENTURY_RE = re.compile(
    r"\b(?:(half)\s+a|(?:a\s+)?(quarter)(?:\s+of\s+a|[\s-])|(?:over|more\s+than|nearly|almost|about|for)\s+(a)"
    r"|(\d{1,2}|[a-z]+)[\s-]+(?=centuries))\s*(?:century|centuries)\b",
    re.IGNORECASE)


def _centuries(text: str) -> list[tuple[str, str]]:
    """(as written, value) for each century: ("half a century", "50"), ("a quarter century", "25"),
    ("over a century", "100"), ("two centuries", "200")."""
    out = []
    for m in CENTURY_RE.finditer(text):
        if m.group(1):
            value, said = 50, m.group(0)
        elif m.group(2):
            value, said = 25, m.group(0)
        elif m.group(3):
            value, said = 100, m.group(0)[m.start(3) - m.start():]
        else:
            count = m.group(4).lower()
            if count.isdigit():
                value = int(count) * 100
            elif count in WORD_NUMBERS and 2 <= WORD_NUMBERS[count] < 20:
                value = WORD_NUMBERS[count] * 100
            else:
                continue  # "many centuries", "several centuries": no set number
            said = m.group(0)
        out.append((said.strip(), str(value)))
    return out


def _word_numbers(text: str) -> set[str]:
    """Numbers the facts spell out ("seven days a week", "twenty-five years", "a hundred jobs"), as
    digits. Before, only digits were read, so a site saying "Open seven days a week" didn't back a
    draft's "Open 7 days" and the owner got a false "numbers not in the facts" warning. Only the
    facts side reads words, so every number a draft writes in digits is still checked."""
    out = set()
    for m in WORD_NUMBER_RE.finditer(text):
        if m.group(1):
            out.add(str(WORD_NUMBERS[m.group(1).lower()] + (WORD_NUMBERS[m.group(2).lower()] if m.group(2) else 0)))
        else:
            out.add(str(WORD_NUMBERS[m.group(3).lower()]))
    for m in NUMBER_RUN_RE.finditer(text):
        words = set(re.findall(r"[a-z]+", m.group(0).lower()))
        if words & _SCALE_WORDS:
            out |= {str(v) for v in _run_values(m.group(0))}
    return out | {n for _, n in _dozens(text) + _decades(text) + _centuries(text) + _half_scales(text)}


# "noon" and "midnight" in the facts back a draft's 12pm and 12am. Before, a site saying "Saturday 9am
# to noon" didn't back a draft's "9am to 12pm" and the owner got a false "numbers not in the facts: 12pm".
# Only the facts side reads these words, so every time a draft writes in digits is still checked.
CLOCK_WORDS = {"noon": "t12:00p", "midday": "t12:00p", "midnight": "t12:00a"}
CLOCK_WORD_RE = re.compile(r"\b(%s)\b" % "|".join(CLOCK_WORDS), re.IGNORECASE)


# On the facts side only, a capital M or B right after a number with no $ ("1M customers", "2M+ downloads",
# "3B views") is read as millions or billions too. Before, the site's "1M+ customers" was read as a bare 1, so a
# draft's right "1 million customers" got a false "numbers not in the facts" warning. Lowercase m stays minutes
# or meters.
# The draft side reads them the same way. Before, a made-up "Over 2M customers served" or "5B views" was read as
# a bare 2 or 5, both harmless, so it passed with no warning.
SHORT_SCALE_RE = re.compile(r"(?<![\d.,$])(\d[\d,]*(?:\.\d+)?)(MM|M|Bn|BN|B)(?![A-Za-z])")


def _short_scale_numbers(text: str) -> set[str]:
    return {_norm_number(m.group(1) + m.group(2).lower()) for m in SHORT_SCALE_RE.finditer(text)}


# A site's "half off" or "half price" is 50 off. Before, a site saying "Half off appetizers on Tuesdays" didn't
# back a draft's right "50% off appetizers", so the owner's own deal got a false "numbers not in the facts"
# warning. Read on the facts side only, since a draft's "half" ("half an hour", "half the time") is often no deal.
HALF_OFF_RE = re.compile(r"\bhalf[\s-]+(?:off|price[sd]?)\b", re.IGNORECASE)


# A small number spelled out as a percent or a price ("five percent off", "three dollars", "two bucks") is a
# claim too, like "5%" and "$3". Before, the spelled-out word counted as harmless, so a made-up "five percent
# off" passed with no warning while "5% off" was flagged. Plain small words ("two clicks") stay harmless.
SMALL_WORD_PRICE_RE = re.compile(
    r"\b(zero|one|two|three|four|five)[\s-]+(?:percent|per[\s-]?cent|dollars?|bucks?)\b", re.IGNORECASE)


def unsupported_numbers(text: str, facts_text: str) -> list[str]:
    known = {n for _, n in _numbers(facts_text)} | _word_numbers(facts_text) | _short_scale_numbers(facts_text) \
        | {CLOCK_WORDS[w.lower()] for w in CLOCK_WORD_RE.findall(facts_text)} \
        | ({"50"} if HALF_OFF_RE.search(facts_text) else set())
    found, flagged = [], set()
    for m, n in _numbers(text):
        ok = _time_ok(n, known) if n.startswith("t") else (n in known or _harmless(m, n))
        if n and not ok and m.strip() not in found:
            found.append(m.strip())
            flagged.add(n)
    # Numbers the draft spells out are checked too. One already flagged in digits ("7 days, seven
    # days a week") is listed once.
    short = [(m.group(0), _norm_number(m.group(1) + m.group(2).lower())) for m in SHORT_SCALE_RE.finditer(text)]
    for m, n in _draft_word_numbers(text) + _dozens(text) + _decades(text) + _centuries(text) + short:
        if n not in known and n not in HARMLESS and n not in flagged:
            found.append(m)
            flagged.add(n)
    for m in SMALL_WORD_PRICE_RE.finditer(text):
        n = str(WORD_NUMBERS[m.group(1).lower()])
        if n not in known and n not in flagged:
            found.append(m.group(0))
            flagged.add(n)
    return found


def check_drafts(brand: Brand, drafts: list[dict]) -> None:
    """Adds meta.warnings and meta.claims to each draft in place."""
    facts = brand.brief()
    for d in drafts:
        meta = d.setdefault("meta", {})
        text = f"{d['title']}\n{d['body']}"
        warnings = brand.lint(text) + meta.get("limit_warnings", [])
        # Internal reports are full of scores and counts, so only public copy gets the number check.
        numbers = [] if d["kind"] in INTERNAL_KINDS else unsupported_numbers(text, facts)
        if numbers:
            warnings.append("numbers not in the facts: " + ", ".join(numbers))
        meta["warnings"] = warnings
        meta.setdefault("claims", [])

    checkable = [d for d in drafts if d["kind"] not in INTERNAL_KINDS]
    if not checkable or not brand.get("checks", {}).get("claim_check", True):
        return

    listing = "\n\n".join(f"### Draft {i}\n{d['title']}\n{d['body']}" for i, d in enumerate(checkable))
    result = llm.structured(
        "You are a strict fact checker for a marketing agency. You protect the client from "
        "publishing anything false or risky.",
        "Below is the client's fact sheet, then some marketing drafts. For each draft, list "
        "every claim about the business that the fact sheet does not support (services, "
        "prices, hours, history, awards, reviews, guarantees, response times, comparisons to "
        "competitors). Also flag risky wording even if it might be true: guarantees, 'best', "
        "'#1', 'cheapest', health or safety promises, and anything that sounds like a "
        "testimonial. General helpful tips that are not claims about this business are fine. "
        "If a draft is clean, return an empty list for it.\n\n"
        f"# Fact sheet\n{facts}\n\n# Drafts\n{listing}",
        CLAIM_SCHEMA,
        effort="low",
    )
    for d in checkable:
        d["meta"]["claims_checked"] = True
    for item in result["drafts"]:
        if 0 <= item["index"] < len(checkable):
            checkable[item["index"]]["meta"]["claims"] = [
                f"\"{c['quote']}\": {c['problem']}" for c in item["unsupported_claims"]
            ]
