"""The [CONFIRM: ...] blanks the writers leave when the website didn't say something.

Customers fill a blank once, right on the card. We remember the answer for the business, fill the
same blank in every other draft, and tell the writers about it so new drafts use it directly.
Some blanks are never the owner's job (first names, unsubscribe links): those are fixed automatically.
"""
from __future__ import annotations

import re

from . import brand as brands
from .brand import Brand

BLANK_RE = re.compile(r"\[CONFIRM:?\s*([^\]]*)\]", re.I)
FIRST_NAME_RE = re.compile(r"first.?name|merge field|recipient.?s? name|customer.?s? name", re.I)
# A name blank about the writer's side (a sign-off) is the owner's to fill. "{first_name}" is the reader,
# so turning "[CONFIRM: owner's first name]" into it signed the email to Jane "Thanks, Jane".
SENDER_NAME_RE = re.compile(r"\b(owner|sender|signer|signature|sign.?off|your|my|our|founder|ceo|manager|author|staff)\b", re.I)
READER_RE = re.compile(r"recipient|reader|customer|client|subscriber|merge field", re.I)  # "your customer's first name" is the reader
UNSUB_RE = re.compile(r"unsubscribe|opt.?out", re.I)


def key(question: str) -> str:
    q = re.sub(r"['\u2019]s\b", "", question.lower())  # "the business's phone" is the same blank as "phone"
    q = re.sub(r"[^a-z0-9 ]+", " ", q)
    q = re.sub(r"\b(the|business|company|our|your|a|an)\b", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def find(text: str) -> list[str]:
    """Unique blank questions in order, e.g. ['phone number', 'what the tune up includes']."""
    seen, out = set(), []
    for m in BLANK_RE.finditer(text or ""):
        q = m.group(1).strip() or "missing detail"
        if key(q) not in seen:
            seen.add(key(q))
            out.append(q)
    return out


def known(b: Brand) -> dict[str, str]:
    """Answers we already have for this business, by key()."""
    out = {key(q): a for q, a in (b.get("owner_answers") or {}).items() if str(a).strip()}
    phone, hours = str(b.get("phone") or "").strip(), str(b.get("hours") or "").strip()
    if phone:
        for q in ("phone number", "phone"):
            out.setdefault(key(q), phone)
    if hours:
        out.setdefault(key("hours"), hours)
    if phone and hours:  # a "phone and hours" blank needs both, never just the phone
        for q in ("phone and hours", "hours and phone"):
            out.setdefault(key(q), f"{phone}, {hours}")
    return out


def _sub(text: str, answers: dict[str, str], is_email: bool) -> str:
    def repl(m: re.Match) -> str:
        q = m.group(1).strip()
        if is_email and FIRST_NAME_RE.search(q) and (READER_RE.search(q) or not SENDER_NAME_RE.search(q)):
            return "{first_name}"
        if is_email and UNSUB_RE.search(q):
            return ""  # every email already gets a real unsubscribe link in the footer
        return answers.get(key(q), m.group(0))
    out = BLANK_RE.sub(repl, text or "")
    return re.sub(r"\n[ \t]*(?:\n[ \t]*){2,}", "\n\n", out).rstrip() if out != text else out


def fill(draft: dict, b: Brand, is_email: bool) -> tuple[str, str] | None:
    """New (title, body) with every blank we can answer filled, or None if nothing changed."""
    answers = known(b)
    title, body = _sub(draft["title"], answers, is_email), _sub(draft["body"], answers, is_email)
    return (title, body) if (title, body) != (draft["title"], draft["body"]) else None


def remember(b: Brand, pairs: dict[str, str]) -> Brand:
    """Save the owner's answers to the business profile, so every draft and future writer has them."""
    data = dict(b.data)
    saved = dict(data.get("owner_answers") or {})
    for q, a in pairs.items():
        a = a.strip()
        if a:
            saved[q.strip()[:200]] = a[:2000]
            if key(q) in ("phone number", "phone") and not data.get("phone"):
                data["phone"] = a[:60]
    data["owner_answers"] = saved
    brands.save_profile(b.slug, data)
    return brands.load(b.slug)
