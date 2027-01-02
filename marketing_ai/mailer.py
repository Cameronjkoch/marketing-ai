"""Send approved email drafts to a client's contact list.

Dry run by default: each email is written to data/outbox as a .eml file you can
open in Outlook or Mail, and nothing leaves the computer. Real sending needs SMTP
settings in .env and EMAIL_DRY_RUN=0. SMTP works with Gmail, Outlook, Mailchimp
Transactional, SendGrid, Resend and most others.
"""
import csv
import io
import json
import os
import re
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from . import config, images
from .brand import Brand

EMAIL_KINDS = ("newsletter", "email_sequence", "outreach_email")
ONE_TO_ONE = ("outreach_email",)  # goes to meta["to"] only, not the contact list
OUTBOX = config.DATA_DIR / "outbox"
EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}$")
_MAILTO_RE = re.compile(r"^mailto:([^?]*)(?:\?.*)?$", re.I)


def clean_address(text) -> str:
    """One address as typed or copied, lowercase. An address copied from a website's email link
    ("mailto:jane@x.com", maybe with "?subject=Hi") used to pass as is, so it was saved with
    "mailto:" in front, the send failed and an opt out of jane@x.com didn't match it."""
    s = str(text or "").strip()
    m = _MAILTO_RE.match(s)
    return (m.group(1) if m else s).strip().lower()


PLACEHOLDER_RE = re.compile(r"\[CONFIRM(?![a-z])[^\]]*\]", re.I)  # not "[Confirmed]", see blanks.BLANK_RE
MAX_ATTACH_BYTES = 10 * 1024 * 1024  # all images on one email together, so it isn't bounced or clipped


def is_email(draft: dict) -> bool:
    return draft["kind"] in EMAIL_KINDS


def recipients(draft: dict, brand: Brand) -> list[dict]:
    if draft["kind"] in ONE_TO_ONE:
        # Cleaned like the growth API does since 12-17, so an outreach draft saved before then with
        # "mailto:Owner@X.com" sends to owner@x.com instead of failing as "no valid recipient".
        to = clean_address(draft.get("meta", {}).get("to", ""))
        ok = EMAIL_RE.match(to) and to not in unsubscribed(brand)
        return [{"email": to, "first_name": draft.get("meta", {}).get("first_name", "")}] if ok else []
    return contacts(brand)


def smtp_settings() -> dict:
    s = {"host": os.getenv("SMTP_HOST", "").strip(), "port": int(os.getenv("SMTP_PORT", "587") or 587),
         "user": os.getenv("SMTP_USER", "").strip(), "password": os.getenv("SMTP_PASSWORD", ""),
         "from": os.getenv("SMTP_FROM", "").strip() or os.getenv("SMTP_USER", "").strip()}
    # Customer newsletters can go out from their own address (e.g. news@send.ravenmarkx.com), so a
    # bad list can't hurt delivery of Ravenmark's own sign-in emails. Falls back to SMTP_FROM.
    s["newsletter_from"] = os.getenv("NEWSLETTER_FROM", "").strip() or s["from"]
    s["dry_run"] = config.mock_mode() or os.getenv("EMAIL_DRY_RUN", "1") != "0" or not (s["host"] and s["from"])
    return s


# ---------- Per-client sender settings ----------

SENDER_FIELDS = ("from_name", "reply_to", "mailing_address")


def sender(brand: Brand) -> dict:
    p = brand.folder / "email_settings.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_sender(brand: Brand, form: dict) -> dict:
    data = {k: (form.get(k) or "").strip() for k in SENDER_FIELDS}
    # Cleaned like the contact list, so an address copied from the owner's own email link
    # ("mailto:jane@shop.com") is saved as jane@shop.com. Before, it was refused as not an email address.
    data["reply_to"] = clean_address(data["reply_to"])
    if data["reply_to"] and not EMAIL_RE.match(data["reply_to"]):
        raise ValueError("Reply-to must be an email address.")
    brand.folder.mkdir(parents=True, exist_ok=True)
    (brand.folder / "email_settings.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


# ---------- Contacts (kept out of git, see .gitignore) ----------

def _list_path(brand: Brand):
    return brand.folder / "email_list.csv"


def _unsub_path(brand: Brand):
    return brand.folder / "unsubscribed.txt"


def unsubscribed(brand: Brand) -> set[str]:
    p = _unsub_path(brand)
    return {l.strip().lower() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()} if p.exists() else set()


def contacts(brand: Brand, include_unsubscribed: bool = False) -> list[dict]:
    p = _list_path(brand)
    if not p.exists():
        return []
    out, seen, unsub = [], set(), unsubscribed(brand)
    for row in csv.reader(io.StringIO(p.read_text(encoding="utf-8"))):
        email = clean_address(row[0]) if row else ""  # lists saved before mailto: was cleaned
        if not EMAIL_RE.match(email):
            continue
        if email in seen or (email in unsub and not include_unsubscribed):
            continue
        seen.add(email)
        out.append({"email": email, "first_name": (row[1].strip() if len(row) > 1 else "")})
    return out


_ANGLE_RE = re.compile(r"<([^<>\s]+)>")


def _contact_from_row(line: str) -> list[str] | None:
    """A pasted row whose email isn't first: a spreadsheet with the name column first
    ("Jane Smith<tab>jane@example.com"), cells in quotes, or "Jane Smith <jane@example.com>"
    copied from an email app. Returns [email, first name] or None when the row has no one email."""
    cells = [c.strip().strip('"').strip("'").strip() for c in re.split(r"[,\t;]", line)]
    emails, names = [], []
    for c in cells:
        m = _ANGLE_RE.search(c)
        if m and EMAIL_RE.match(m.group(1).strip()):
            emails.append(m.group(1).strip())
            before = c[:m.start()].strip().strip('"').strip("'").strip()
            if before:
                names.append(before)
        elif EMAIL_RE.match(clean_address(c)):
            emails.append(clean_address(c))
        elif c and not emails:
            names.append(c)
    if len(emails) != 1:
        return None
    # One name cell ("Jane Smith") gives Jane. Two or more (first and last, or last and first) can't be
    # told apart, so leave the name blank rather than greet someone by their last name.
    first = names[0].split()[0] if len(names) == 1 else ""
    return [emails[0].lower(), first]


# An address inside a pasted line: after "mailto:", inside quotes or <>, or before a comma or a full stop.
_EMAIL_IN_TEXT_RE = re.compile(r"[^@\s,;:<>\"'()]+@[^@\s,;:<>\"'()]+\.[A-Za-z]{2,}")


def _emails_in(line: str) -> list[str]:
    """Every email address written anywhere on a line, lowercase. The Unsubscribed box only kept a
    line that was a bare address, so "jane@x.com," or "Jane <jane@x.com>" was dropped without a
    word and Jane kept getting email. For opt outs, any address on the line counts."""
    return [e.lower() for e in _EMAIL_IN_TEXT_RE.findall(line) if EMAIL_RE.match(e)]


def save_contacts(brand: Brand, contacts_text: str, unsub_text: str) -> tuple[int, list[str]]:
    """Each contacts line is 'email, first name' (name optional). Returns (saved, rejected lines)."""
    rows, bad = [], []
    for line in contacts_text.splitlines():
        if not line.strip():
            continue
        # Only the cell right after the email is the name. A spreadsheet row with more columns
        # ("jane@x.com,Jane,Smith,555-0100") used to keep all of them, so the email said
        # "Hi Jane,Smith,555-0100,". An empty name cell stays empty, never the next column.
        parts = [p.strip() for p in re.split(r"[,\t;]", line)]
        if EMAIL_RE.match(clean_address(parts[0])):
            name = parts[1].strip('"').strip("'").strip() if len(parts) > 1 else ""
            rows.append([clean_address(parts[0]), "" if "@" in name else name])  # never greet "Hi b@x.com"
        elif found := _contact_from_row(line):
            rows.append(found)
        else:
            bad.append(line.strip())
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    brand.folder.mkdir(parents=True, exist_ok=True)
    _list_path(brand).write_text(buf.getvalue(), encoding="utf-8")
    unsub = sorted({e for l in unsub_text.splitlines() for e in _emails_in(l)})
    _unsub_path(brand).write_text("\n".join(unsub) + ("\n" if unsub else ""), encoding="utf-8")
    return len(rows), bad


# ---------- One-click unsubscribe ----------

def _sig(slug: str, email: str) -> str:
    import hashlib
    import hmac
    key = (config.SECRET_KEY or "dev-only").encode()
    return hmac.new(key, f"unsub|{slug}|{email.lower()}".encode(), hashlib.sha256).hexdigest()[:24]


def unsubscribe_url(brand: Brand, email: str) -> str:
    import base64
    if not config.PUBLIC_URL:
        return ""
    token = base64.urlsafe_b64encode(email.lower().encode()).decode().rstrip("=")
    return f"{config.PUBLIC_URL}/u/{brand.slug}/{token}/{_sig(brand.slug, email)}"


def read_unsubscribe(slug: str, token: str, sig: str) -> str | None:
    """The email address in a genuine unsubscribe link, or None if the link was altered."""
    import base64
    import hmac
    try:
        email = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode()
    except Exception:
        return None
    # Bytes, not str: compare_digest raises TypeError on a str with a non-ASCII character, so a link
    # with an altered signature like ".../é" crashed with a 500 instead of showing the bad-link page.
    return email if EMAIL_RE.match(email) and hmac.compare_digest(sig.encode(), _sig(slug, email).encode()) else None


def unsubscribe(brand: Brand, email: str):
    email = email.strip().lower()
    if email in unsubscribed(brand):
        return
    brand.folder.mkdir(parents=True, exist_ok=True)
    with open(_unsub_path(brand), "a", encoding="utf-8") as f:
        f.write(email + "\n")


# ---------- Rules that must pass before anything is scheduled ----------

def blockers(draft: dict, brand: Brand) -> list[str]:
    out = []
    if PLACEHOLDER_RE.search(draft["title"] + draft["body"]):
        out.append("Fill in the blanks in [brackets] first.")
    if is_email(draft):
        cfg = sender(brand)
        if not cfg.get("mailing_address"):
            out.append("Add your business mailing address under Email your customers on Home. The law requires it in marketing email.")
        if not cfg.get("reply_to"):
            out.append("Add the email address replies should go to, under Email your customers on Home.")
        if draft["kind"] in ONE_TO_ONE:
            if not recipients(draft, brand):
                out.append("This email has no valid recipient, or they unsubscribed.")
        elif not contacts(brand):
            out.append("Add your customer email list under Email your customers on Home. Only people who agreed to get emails.")
        if sum(p.stat().st_size for _, p in attachments(draft)) > MAX_ATTACH_BYTES:
            out.append(f"The images on this email add up to more than {MAX_ATTACH_BYTES // (1024 * 1024)} MB. Remove one or use smaller ones.")
    return out


def attachments(draft: dict) -> list[tuple[str, object]]:
    """(file name the reader sees, path on disk) for each image on the draft, in order."""
    out = []
    if not draft.get("id") or not draft.get("meta"):
        return out
    for n, name in enumerate(images.names(draft), 1):
        p = images.path(draft["id"], name)
        if p:
            out.append((f"image-{n}.{name.rsplit('.', 1)[1]}", p))
    return out


# ---------- Building and sending ----------

# "{first_name}'s" with no name to fill. Before, it became "there's shop" in the body and
# "A quick idea for's shop" in the subject. "your" reads right in both.
_POSSESSIVE_RE = re.compile(r"\{first_name\}['\u2019]s\b")
_SENTENCE_START_RE = re.compile(r"(^|[.!?]\s+|\n\s*)\{first_name\}['\u2019]s\b")


def _no_name_possessive(text: str) -> str:
    text = _SENTENCE_START_RE.sub(lambda m: m.group(1) + "Your", text)
    return _POSSESSIVE_RE.sub("your", text)


def greeting_name(first_name) -> str:
    """A first name as it should read in "Hi Jane,". Lists exported from sign-up forms often hold
    names typed all lowercase or all caps, so emails went out as "Hi jane," or "Hi JANE,". Those two
    are fixed. A name with mixed case ("DeShawn", "McKay") is the person's own spelling, so it's kept,
    and so are short caps like "AJ" or "TJ", which are often the real name."""
    s = " ".join(str(first_name or "").split())
    if s == s.lower():
        return re.sub(r"[^\W\d_]+", lambda m: m.group(0)[:1].upper() + m.group(0)[1:], s)
    if s == s.upper():
        return " ".join(re.sub(r"[^\W\d_]+", lambda m: m.group(0)[:1] + m.group(0)[1:].lower(), w)
                        if sum(c.isalpha() for c in w) >= 3 else w for w in s.split())
    return s


def subject_for(draft: dict, first_name: str = "") -> str:
    """The subject line, with {first_name} filled in like the body, or dropped neatly when there's no name."""
    first_name = greeting_name(first_name)
    # One line only. A title with a line break (pasted, or written by an agent) made EmailMessage
    # refuse the Subject header, so the send failed every time and the draft sat stuck as approved.
    s = re.sub(r"^Follow-up \d+:\s*", "", " ".join(draft["title"].split()))
    if first_name:
        return " ".join(s.replace("{first_name}", first_name).split())
    if "{first_name}" not in s:
        return s
    s = _POSSESSIVE_RE.sub("your", s)  # "A quick idea for {first_name}'s shop" -> "A quick idea for your shop"
    s = re.sub(r"^\{first_name\}\s*[,:!\-]?\s*", "", s)  # "{first_name}, your checklist" -> "your checklist"
    s = re.sub(r"\s*,?\s*\{first_name\}", "", s)  # "Quick question, {first_name}?" -> "Quick question?"
    s = re.sub(r"\s+", " ", s).strip(" ,:-")
    return s[:1].upper() + s[1:]


def build(draft: dict, brand: Brand, to: str, first_name: str = "") -> EmailMessage:
    s, cfg = smtp_settings(), sender(brand)
    reply_to = cfg.get("reply_to") or s["from"]
    unsub = unsubscribe_url(brand, to)
    first_name = greeting_name(first_name)
    body = draft["body"] if first_name else _no_name_possessive(draft["body"])
    body = body.replace("{first_name}", first_name or "there").rstrip()
    body += f"\n\n--\n{brand.name}\n{cfg.get('mailing_address', '')}\n"
    if draft["kind"] in ONE_TO_ONE:  # a personal note reads better with a reply opt out; the header link still covers inbox buttons
        body += "Not interested? Just reply and say so, and I won't email you again.\n"
    else:
        body += f"Unsubscribe: {unsub}\n" if unsub else "To stop these emails, reply with \"unsubscribe\".\n"
    msg = EmailMessage()
    msg["Subject"] = subject_for(draft, first_name)
    msg["From"] = formataddr((cfg.get("from_name") or brand.name, s["newsletter_from"] or "dry-run@example.invalid"))
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
    links = ([f"<{unsub}>"] if unsub else []) + ([f"<mailto:{reply_to}?subject=unsubscribe>"] if reply_to else [])
    if links:
        msg["List-Unsubscribe"] = ", ".join(links)
    if unsub:
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"  # Gmail and Yahoo's one-click button
    msg["Date"] = formatdate(localtime=True)
    frm = s["newsletter_from"]
    msg["Message-ID"] = make_msgid(domain=(frm.split("@")[-1] if "@" in frm else "localhost"))
    msg.set_content(body)
    for fname, p in attachments(draft):
        ext = fname.rsplit(".", 1)[1]
        msg.add_attachment(p.read_bytes(), maintype="image", subtype=images.MIME[ext].split("/")[1], filename=fname)
    return msg


def _resend_api(m: EmailMessage, api_key: str, ctx, timeout: int = 10):
    import base64
    import urllib.error
    import urllib.request
    payload = {"from": m["From"], "to": [m["To"]], "subject": m["Subject"],
               "text": m.get_body(("plain",)).get_content() if m.get_body(("plain",)) else m.get_content()}
    html_part = m.get_body(("html",))
    if html_part is not None and html_part.get_content_type() == "text/html":
        payload["html"] = html_part.get_content()
    if m["Reply-To"]:
        payload["reply_to"] = m["Reply-To"]
    if m["Bcc"]:
        payload["bcc"] = [m["Bcc"]]
    files = [{"filename": a.get_filename(), "content": base64.b64encode(a.get_content()).decode()}
             for a in m.iter_attachments() if a.get_filename()]
    if files:
        payload["attachments"] = files
    if m["List-Unsubscribe"]:
        payload["headers"] = {"List-Unsubscribe": m["List-Unsubscribe"]}
        if m["List-Unsubscribe-Post"]:
            payload["headers"]["List-Unsubscribe-Post"] = m["List-Unsubscribe-Post"]
    req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                          "User-Agent": "Ravenmark/1.0"})
    # Resend allows 10 requests a second per team by default and answers 429 with a retry-after header
    # (https://resend.com/docs/api-reference/rate-limit). A newsletter sent to a list in a tight loop could
    # hit that, and each 429 used to count as a failed recipient who simply never got the email.
    for attempt in range(RESEND_429_TRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < RESEND_429_TRIES:
                _sleep(_retry_after(e.headers.get("retry-after") if e.headers else None))
                continue
            raise RuntimeError(f"Resend said {e.code}: {e.read()[:200].decode(errors='replace')}") from None


RESEND_429_TRIES = 3  # retries after a 429, each waiting retry-after seconds (capped), before it counts as failed


def _sleep(seconds: float):
    import time
    time.sleep(seconds)


def _retry_after(value) -> float:
    """Seconds to wait from a retry-after header, kept between 0.5 and 5 so a send never stalls for long."""
    try:
        return min(max(float(value), 0.5), 5.0)
    except (TypeError, ValueError):
        return 1.0


def _deliver(messages: list[EmailMessage], force_real: bool = False) -> dict:
    s = smtp_settings()
    if force_real and s["host"] and s["from"]:
        s["dry_run"] = False  # only for Ravenmark's own emails, never client newsletters
    log = {"mode": "dry run" if s["dry_run"] else "smtp", "sent": 0, "failed": [], "at": datetime.now().isoformat(timespec="seconds")}
    if s["dry_run"]:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for n, m in enumerate(messages, 1):
            safe_to = re.sub(r"[^\w.@-]", "_", m["To"])
            (OUTBOX / f"{stamp}-{n:03d}-{safe_to}.eml").write_bytes(bytes(m))
            log["sent"] += 1
        log["where"] = str(OUTBOX)
        return log
    ctx = ssl.create_default_context()
    try:
        import truststore
        ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        pass
    if s["host"].endswith("resend.com") and s["password"]:
        # Resend's web API over https. Hosts like Render often block the SMTP ports, which made sends hang.
        log["mode"] = "resend api"
        for m in messages:
            try:
                _resend_api(m, s["password"], ctx)
                log["sent"] += 1
            except Exception as e:
                log["failed"].append(f"{m['To']}: {e}")
        return log
    smtp = smtplib.SMTP_SSL(s["host"], s["port"], context=ctx, timeout=30) if s["port"] == 465 \
        else smtplib.SMTP(s["host"], s["port"], timeout=30)
    with smtp:
        if s["port"] != 465:
            smtp.starttls(context=ctx)
        if s["user"]:
            smtp.login(s["user"], s["password"])
        for m in messages:
            try:
                smtp.send_message(m)
                log["sent"] += 1
            except smtplib.SMTPException as e:
                log["failed"].append(f"{m['To']}: {e}")
    return log


def system_email_ready() -> bool:
    s = smtp_settings()
    return bool(s["host"] and s["from"])


def send_system(to: str, subject: str, text: str, html: str = "") -> bool:
    """Ravenmark's own emails (sign-in links). These go out for real whenever SMTP is set up,
    even while EMAIL_DRY_RUN keeps client newsletters from sending. Returns False if SMTP isn't set up."""
    if not system_email_ready():
        return False
    s = smtp_settings()
    msg = EmailMessage()
    msg["From"] = formataddr(("Ravenmark", s["from"]))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=s["from"].split("@")[-1])
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    log = _deliver([msg], force_real=True)
    if log["failed"]:
        raise RuntimeError(log["failed"][0])
    return True


def send_draft(draft: dict, brand: Brand) -> dict:
    """Send to the whole contact list. Re-checks the rules first, since things may have changed since scheduling."""
    problems = blockers(draft, brand)
    if problems:
        raise ValueError(" ".join(problems))
    people = recipients(draft, brand)
    msgs = [build(draft, brand, c["email"], c["first_name"]) for c in people]
    bcc = os.getenv("OUTREACH_BCC", "").strip()
    if draft["kind"] in ONE_TO_ONE and EMAIL_RE.match(bcc):  # a copy of each one-to-one email for the sender's own inbox
        for m in msgs:
            m["Bcc"] = bcc
    log = _deliver(msgs)
    log["recipients"] = len(people)
    return log


def send_test(draft: dict, brand: Brand, to: str) -> dict:
    to = clean_address(to)  # "mailto:me@x.com" copied from an email link, same as the reply-to box
    if not EMAIL_RE.match(to):
        raise ValueError("Enter a valid email address for the test.")
    msg = build(draft, brand, to, "Test")
    msg.replace_header("Subject", "[TEST] " + msg["Subject"])
    return _deliver([msg])
