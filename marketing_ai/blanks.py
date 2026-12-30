"""The [CONFIRM: ...] blanks the writers leave when the website didn't say something.

Customers fill a blank once, right on the card. We remember the answer for the business, fill the
same blank in every other draft, and tell the writers about it so new drafts use it directly.
Some blanks are never the owner's job (first names, unsubscribe links): those are fixed automatically.
"""
from __future__ import annotations

import re

from . import brand as brands
from .brand import Brand

# "CONFIRM" as a whole word only. "[Confirmed]" or "[Confirmation number]" typed by an owner is their own
# text, but it read as a blank asking "ed?" and the email could never be sent.
BLANK_RE = re.compile(r"\[CONFIRM(?![a-z]):?\s*([^\]]*)\]", re.I)
FIRST_NAME_RE = re.compile(r"first.?name|merge field|recipient.?s? name|customer.?s? name", re.I)
# A name blank about the writer's side (a sign-off) is the owner's to fill. "{first_name}" is the reader,
# so turning "[CONFIRM: owner's first name]" into it signed the email to Jane "Thanks, Jane".
SENDER_NAME_RE = re.compile(r"\b(owner|sender|signer|signature|sign.?off|your|my|our|founder|ceo|manager|author|staff)\b", re.I)
READER_RE = re.compile(r"recipient|reader|customer|client|subscriber|merge field", re.I)  # "your customer's first name" is the reader
UNSUB_RE = re.compile(r"unsubscribe|opt.?out", re.I)
# A bare "[CONFIRM]" says nothing about what it needs, so two of them are two different questions and the
# same blank on another card is not this one. Each gets its own box and is filled on its own card only.
BARE = "missing detail"
BARE_RE = re.compile(r"missing detail(?: \d+)?")


def _bare_name(n: int) -> str:
    return BARE if n == 1 else f"{BARE} {n}"


def key(question: str) -> str:
    q = re.sub(r"['\u2019]s\b", "", question.lower())  # "the business's phone" is the same blank as "phone"
    q = re.sub(r"\s*[&+/]\s*", " and ", q)  # "phone & hours" and "phone/hours" are the "phone and hours" blank
    q = re.sub(r"[^a-z0-9 ]+", " ", q)
    q = re.sub(r"\b(the|business|company|our|your|a|an)\b", " ", q)
    # "opening hours", "store hours" and "hours of operation" are the "hours" blank, "telephone" is the phone,
    # so the owner's one answer fills them all. "holiday hours" is a different question and stays its own.
    q = re.sub(r"\b(?:opening|open|store|shop|office|operating)\s+hours\b|\bhours\s+of\s+operation\b", "hours", q)
    q = re.sub(r"\btelephone\b", "phone", q)
    return re.sub(r"\s+", " ", q).strip()


def find(text: str) -> list[str]:
    """Unique blank questions in order, e.g. ['phone number', 'what the tune up includes']."""
    seen, out, bare = set(), [], 0
    for m in BLANK_RE.finditer(text or ""):
        q = m.group(1).strip()
        if not q:
            bare += 1
            out.append(_bare_name(bare))
        elif key(q) not in seen:
            seen.add(key(q))
            out.append(q)
    return out


def known(b: Brand) -> dict[str, str]:
    """Answers we already have for this business, by key()."""
    out = {key(q): a for q, a in (b.get("owner_answers") or {}).items() if str(a).strip()}
    # An answer the owner typed on a card counts the same as the profile, so after answering "hours" once,
    # a "phone and hours" blank on another card fills from the saved phone plus that answer.
    phone = str(b.get("phone") or out.get(key("phone number")) or out.get(key("phone")) or "").strip()
    hours = str(b.get("hours") or out.get(key("hours")) or "").strip()
    if phone:
        for q in ("phone number", "phone"):
            out.setdefault(key(q), phone)
    if hours:
        out.setdefault(key("hours"), hours)
    if phone and hours:  # a "phone and hours" blank needs both, never just the phone
        for q in ("phone and hours", "hours and phone", "phone number and hours", "hours and phone number"):
            out.setdefault(key(q), f"{phone}, {hours}")
    return out


def _sub(text: str, answers: dict[str, str], is_email: bool, local: dict[str, str] | None = None,
         bare: list[int] | None = None) -> str:
    bare = [0] if bare is None else bare  # bare blanks seen so far, counted across title and body like find()

    def repl(m: re.Match) -> str:
        q = m.group(1).strip()
        if not q:
            bare[0] += 1
            return str((local or {}).get(_bare_name(bare[0])) or "").strip() or m.group(0)
        if is_email and FIRST_NAME_RE.search(q) and (READER_RE.search(q) or not SENDER_NAME_RE.search(q)):
            return "{first_name}"
        if is_email and UNSUB_RE.search(q):
            return ""  # every email already gets a real unsubscribe link in the footer
        return answers.get(key(q), m.group(0))
    out = BLANK_RE.sub(repl, text or "")
    return re.sub(r"\n[ \t]*(?:\n[ \t]*){2,}", "\n\n", out).rstrip() if out != text else out


def fill(draft: dict, b: Brand, is_email: bool, local: dict[str, str] | None = None) -> tuple[str, str] | None:
    """New (title, body) with every blank we can answer filled, or None if nothing changed.
    `local` is what the owner typed on this card, for its bare [CONFIRM] blanks ("missing detail 2")."""
    answers, bare = known(b), [0]
    title, body = _sub(draft["title"], answers, is_email, local, bare), _sub(draft["body"], answers, is_email, local, bare)
    return (title, body) if (title, body) != (draft["title"], draft["body"]) else None


def remember(b: Brand, pairs: dict[str, str]) -> Brand:
    """Save the owner's answers to the business profile, so every draft and future writer has them."""
    data = dict(b.data)
    saved = dict(data.get("owner_answers") or {})
    for q, a in pairs.items():
        a = a.strip()
        if a and not BARE_RE.fullmatch(q.strip()):  # a bare blank's answer belongs to its own card only
            saved[q.strip()[:200]] = a[:2000]
            if key(q) in ("phone number", "phone") and not data.get("phone"):
                data["phone"] = a[:60]
    data["owner_answers"] = saved
    brands.save_profile(b.slug, data)
    return brands.load(b.slug)
