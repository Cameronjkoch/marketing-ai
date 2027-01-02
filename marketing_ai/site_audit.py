"""Deterministic technical checks on a client's homepage.

These are facts we can measure without an LLM. The SEO agent gets them as
evidence so its recommendations point at real problems on the real site.
"""
import codecs
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

USER_AGENT = "Mozilla/5.0 (compatible; Ravenmark/1.0; site audit for a client)"
AI_CRAWLERS = ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "OAI-SearchBot"]


def _ssl_context() -> ssl.SSLContext:
    """Trust the same certificates the OS and browsers do. Python's bundled list misses
    some intermediate certs on Windows, which made real sites look unreachable."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            return ssl.create_default_context()


_SSL = _ssl_context()


BLOCKED = -1  # status for addresses we refuse to fetch


def _parse(url: str):
    """urlparse, or None for an address it can't read. A site's own HTML can hold a broken link
    like href="http://[oops" (an unclosed bracket), and urlparse raises ValueError on it."""
    try:
        return urlparse(url)
    except ValueError:
        return None


def _join(base: str, link: str) -> str | None:
    """A link made absolute, or None when it can't be read (see _parse)."""
    try:
        full = urljoin(base, link)
    except ValueError:
        return None
    return full if _parse(full) else None


def is_public_url(url: str) -> bool:
    """Only fetch real public websites. On a server, fetching a private or internal address
    (localhost, 10.x, 169.254.169.254 cloud metadata, ...) could leak the host's secrets."""
    p = _parse(url)
    if p is None or p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError, ValueError):
        return False
    return all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in infos)


class _PublicOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_public_url(newurl):
            raise urllib.error.URLError("redirect to a non-public address was blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_PublicOnlyRedirects, urllib.request.HTTPSHandler(context=_SSL))


def _fetch(url: str, timeout: int = 15, landed: list | None = None, kinds: list | None = None) -> tuple[int, str]:
    """Status and HTML for a public page. Pass a list as `landed` to get the address the
    page was really served from after redirects appended to it, and as `kinds` to get its
    Content-Type (lowercase, no parameters, "" when the server sent none)."""
    if not is_public_url(url):
        return BLOCKED, ""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            if landed is not None:
                landed.append(resp.geturl())
            if kinds is not None:
                kinds.append(resp.headers.get_content_type() if resp.headers.get("Content-Type") else "")
            return resp.status, _decode(resp.read(2_000_000), resp.headers.get_content_charset())
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return 0, ""


_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([a-zA-Z0-9_.:-]+)""", re.IGNORECASE)
# Browsers read these labels as windows-1252, which is where curly quotes and dashes live.
_AS_WINDOWS_1252 = {"iso-8859-1", "iso8859-1", "latin-1", "latin1", "us-ascii", "ascii"}


def _charset(name) -> str | None:
    if not name:
        return None
    name = name.decode("ascii", "ignore") if isinstance(name, bytes) else name
    name = name.strip().lower()
    if name in _AS_WINDOWS_1252:
        return "cp1252"
    try:
        return codecs.lookup(name).name
    except LookupError:
        return None


def _decode(raw: bytes, header_charset: str | None = None) -> str:
    """Page bytes as text in the charset the site declares. Older small business sites are often
    saved as windows-1252, and reading them as UTF-8 turned "Joe's" with a curly apostrophe into
    "Joe\ufffds", in the free check report and in the text drafts quote from."""
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8):].decode("utf-8", errors="replace")
    meta = _META_CHARSET.search(raw[:4096])
    meta_charset = _charset(meta.group(1) if meta else None)
    if meta_charset and meta_charset.startswith("utf-16"):
        meta_charset = "utf-8"  # a page that can state its charset in ASCII isn't UTF-16, browsers read it as UTF-8
    declared = _charset(header_charset) or meta_charset
    if declared:
        return raw.decode(declared, errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


# Tags whose whole text is read as one heading or one FAQ question.
_WHOLE_TEXT_TAGS = {"h1", "h2", "h3", "h4", "summary", "dt", "button"}
# Inline tags sit inside a line of text ("Are you <strong>licensed</strong>?"), so they add no space.
# Any other tag inside a heading (<br>, <div>, <p>) separates words.
_INLINE_TAGS = {"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "dfn", "em", "font", "i", "kbd",
                "mark", "q", "s", "samp", "small", "span", "strong", "sub", "sup", "time", "u", "var"}


def _is_pixel(attrs: dict) -> bool:
    """True for an <img> sized 1x1 or smaller by its width and height attributes (a tracking pixel)."""
    def size(v):
        m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(?:px)?\s*$", v or "")
        return float(m.group(1)) if m else None
    w, h = size(attrs.get("width")), size(attrs.get("height"))
    return w is not None and h is not None and w <= 1 and h <= 1


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self._title_done = False  # browsers and Google use the first <title>, so later ones are ignored
        self.meta = {}
        self.headings = {"h1": [], "h2": []}
        self.images = 0
        self.images_missing_alt = 0
        self.json_ld = []
        self.microdata_types = []  # itemtype="https://schema.org/Dentist", the older inline schema format
        self.links = []
        self._dropdown_q, self._heading_q = [], []  # FAQ dropdown titles / headings that end in "?"
        self.text_parts = []
        self._stack = []
        self._whole = []  # [tag, text pieces, image alt texts] for each open heading or question tag

    def _separate(self, tag):
        if tag not in _INLINE_TAGS:
            for _, parts, _ in self._whole:
                parts.append(" ")

    def _finish(self, tag):
        """A heading or question tag closed. Record its whole text, bold and linked words included."""
        if not self._whole or self._whole[-1][0] != tag:
            return
        _, parts, alts = self._whole.pop()
        # A heading with no words of its own, only an image (a logo in the h1 is common), is
        # named by the image's alt text, the way browsers and screen readers read it.
        text = " ".join("".join(parts).split()) or " ".join(" ".join(alts).split())
        if not text:
            return
        if tag in self.headings:
            self.headings[tag].append(text)
        if text.endswith("?"):
            if tag in ("summary", "dt"):
                self._dropdown_q.append(text)
            else:
                self._heading_q.append(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._separate(tag)
        self._stack.append((tag, a))
        if tag in _WHOLE_TEXT_TAGS:
            self._whole.append([tag, [], []])
        # Schema written as microdata (itemscope itemtype="https://schema.org/Dentist") is as valid
        # as JSON-LD for Google, and many older themes use it. One itemtype can list several types.
        if a.get("itemtype"):
            for t in a["itemtype"].split():
                if t not in self.microdata_types:
                    self.microdata_types.append(t)
        if tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key:
                # A bare `content` with no value is None. Line breaks and indentation inside the
                # value aren't shown by browsers or Google, so they mustn't count toward its length.
                value = " ".join((a.get("content") or "").split())
                # A theme and an SEO plugin can both print a tag, one of them empty. An empty
                # duplicate shows nothing, so it mustn't erase a real value found before it.
                if value or key not in self.meta:
                    self.meta[key] = value
        elif tag == "img":
            # An <img> inside <noscript> only shows with JavaScript off. It's a tracking pixel
            # (the Facebook Pixel snippet adds one) or a copy of a lazy-loaded photo, not a photo
            # visitors see, so it mustn't count toward "Image alt text".
            # An <img> inside <template> is never shown until a script copies it out.
            if any(t in ("noscript", "template") for t, _ in self._stack[:-1]):
                return
            # A 1x1 tracking pixel (some ad and analytics snippets put one outside <noscript>) isn't
            # a photo, and an image marked aria-hidden, role="presentation" or role="none" is declared
            # decorative, which accessibility checkers accept without alt text. Neither is a photo
            # the owner should be told to describe.
            if _is_pixel(a) or (a.get("aria-hidden") or "").strip().lower() == "true" \
                    or (a.get("role") or "").strip().lower() in ("presentation", "none"):
                return
            self.images += 1
            if not (a.get("alt") or "").strip():
                self.images_missing_alt += 1
            for _, _, alts in self._whole:
                alts.append(a.get("alt") or "")
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        # rel is a list of words matched in any letter case, so rel="Canonical" is a canonical link too.
        elif tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.meta["canonical"] = a.get("href", "")

    def handle_endtag(self, tag):
        # A stray closing tag with no matching open tag (common in sloppy HTML) is ignored.
        # Popping on it would empty the stack and drop the rest of the page's text.
        if not any(t == tag for t, _ in self._stack):
            self._separate(tag)
            return
        while self._stack:
            popped = self._stack.pop()[0]
            if popped == "title" and not any(t == "svg" for t, _ in self._stack):
                self._title_done = True  # some themes print a second <title> (theme plus SEO plugin)
            self._finish(popped)  # a heading left unclosed inside this tag ends here too
            if popped == tag:
                break
        self._separate(tag)

    def handle_data(self, data):
        if not self._stack:
            return
        tag, attrs = self._stack[-1]
        # MIME types match in any letter case, and browsers strip spaces around the type, so
        # type="application/LD+JSON" is still a schema block.
        if tag == "script" and (attrs.get("type") or "").strip().lower() == "application/ld+json":
            self.json_ld.append(data)
            return
        text = " ".join(data.split())  # line breaks and indentation in the HTML aren't page text
        open_tags = {t for t, _ in self._stack}
        # <template> holds markup a script may show later (cart drawers, popups), never shown as is.
        # <select> and <datalist> options are a form's choices (a 50 state list, a country list),
        # not words about the business, so they mustn't count toward "Enough text" or headings.
        if open_tags & {"script", "style", "noscript", "template", "select", "datalist"}:
            return
        if "title" in open_tags:
            # An icon's <svg><title> labels the icon, not the page.
            if text and "svg" not in open_tags and not self._title_done:
                self.title += text
            return
        # Headings and questions are read whole when their tag closes, so a bold or linked word
        # inside one ("Are you <strong>licensed</strong>?") doesn't split it into pieces. The space
        # between two inline tags is kept, so "<span>Joe's</span> <span>AC</span>" reads "Joe's AC".
        for _, parts, _ in self._whole:
            parts.append(data)
        if text:
            self.text_parts.append(text)

    @property
    def questions(self) -> list[str]:
        """FAQ questions. Dropdowns win when a page has them, so a "Still have a question?" heading isn't counted."""
        return self._dropdown_q or self._heading_q


def _schema_name(t):
    """A schema.org type written as its full address ("https://schema.org/FAQPage", as JSON-LD
    allows and microdata requires) shortened to the name ("FAQPage"), the way Google reads it.
    Plain names and other vocabularies are kept as written."""
    if not isinstance(t, str):
        return t
    u = _parse(t.strip())
    if u is not None and u.scheme.lower() in ("http", "https") and (u.hostname or "").removeprefix("www.") == "schema.org":
        return u.path.rstrip("/").rsplit("/", 1)[-1] or t
    return t


def _schema_types(blocks: list[str]) -> list[str]:
    types = []
    for raw in blocks:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            types.append("invalid JSON-LD")
            continue
        # A block can be one object, an object with an @graph, or a list of either. Anything else
        # (null, a number, a string) is valid JSON with no types, and must not break the check.
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            for node in graph if isinstance(graph, list) else [item]:
                if isinstance(node, dict) and "@type" in node:
                    t = node["@type"]
                    types.extend(_schema_name(x) for x in (t if isinstance(t, list) else [t]))
                    types.extend(_site_owner_types(node))
    return types


# Properties of a WebSite or web page that name the business the site belongs to (schema.org:
# publisher is an Organization or Person, about and mainEntity are any Thing).
_OWNER_PROPS = ("publisher", "about", "mainEntity")


def _site_owner_types(node: dict) -> list[str]:
    """Types written inside a WebSite or web page node instead of beside it, like
    {"@type": "WebSite", "publisher": {"@type": "Dentist", ...}}. That is valid schema.org, and the
    owner was told to add business details they already have. Only these site-level nodes are read,
    so an article's publisher or a product's brand (another company) never counts as the business."""
    t = node.get("@type")
    names = [_schema_name(x) for x in (t if isinstance(t, list) else [t]) if isinstance(x, str)]
    if not any(n == "WebSite" or n.endswith("Page") for n in names):
        return []
    found = []
    for prop in _OWNER_PROPS:
        value = node.get(prop)
        for inner in value if isinstance(value, list) else [value]:
            if isinstance(inner, dict) and "@type" in inner:
                it = inner["@type"]
                found.extend(_schema_name(x) for x in (it if isinstance(it, list) else [it]))
    return found


def _page_schema_types(p: "_PageParser") -> list[str]:
    """Schema types from JSON-LD blocks and microdata itemtype attributes, each type once.
    Microdata types are full addresses ("https://schema.org/Dentist"), shortened to the name the
    way JSON-LD writes them."""
    types = []
    for t in _schema_types(p.json_ld):
        if t not in types:
            types.append(t)
    for t in p.microdata_types:
        u = _parse(t)
        if u is None or (u.hostname or "").lower().removeprefix("www.") != "schema.org":
            continue  # other vocabularies (data-vocabulary.org, retired) aren't schema.org types
        name = u.path.rstrip("/").rsplit("/", 1)[-1]
        if name and name not in types:
            types.append(name)
    return types


def _blocked_ai_crawlers(robots: str) -> list[str]:
    """Rough check for AI crawlers disallowed from the whole site.

    Bot names match in any letter case (RFC 9309), and a bot's own group wins over
    "User-agent: *", the way real crawlers read the file."""
    groups, agents, rules, in_rules = {}, [], [], False

    def close():
        for a in agents:
            groups.setdefault(a, []).extend(rules)

    # A byte order mark at the start (saved by some Windows editors) would hide the first
    # "User-agent" line, so strip it.
    for line in robots.lstrip("\ufeff").splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if in_rules:  # a new group starts
                close()
                agents, rules, in_rules = [], [], False
            agents.append(value.lower())
        elif key in ("disallow", "allow"):
            in_rules = True
            rules.append((key, value))
    close()

    def whole_site(path):
        # "/" and "/*" (any number of *) both match every address on the site (RFC 9309).
        return path.startswith("/") and not path.lstrip("/").strip("*") and path.count("/") == 1

    blocked = []
    for bot in AI_CRAWLERS:
        rules = groups.get(bot.lower(), groups.get("*"))
        whole = {kind for kind, path in rules or [] if whole_site(path)}
        if "disallow" in whole and "allow" not in whole:
            blocked.append(bot)
    return sorted(blocked)


def _robots_sitemaps(robots: str) -> list[str]:
    """Sitemap addresses listed in robots.txt ("Sitemap: https://..."), key in any letter case."""
    found = []
    for line in robots.splitlines():
        key, _, value = line.split("#")[0].partition(":")
        value = value.strip()
        if key.strip().lower() == "sitemap" and value.lower().startswith(("http://", "https://")):
            found.append(value)
    return found


def _site_host(url: str) -> str:
    """Host name for "is this link on the same site?". www.example.com and EXAMPLE.com count
    as one site, so a homepage typed without www still finds its own www links."""
    p = _parse(url)
    host = ((p.hostname if p else "") or "").lower()
    return host[4:] if host.startswith("www.") else host


def _same_site(url: str, other: str) -> bool:
    return bool(_site_host(url)) and _site_host(url) == _site_host(other)


# A directory's default page. "/index.html" and "/" are the same page (old sites often link "Home"
# to index.html or index.php), so they must count once and be read once.
_INDEX_PAGE = re.compile(r"/(index|default)\.(html?|php|aspx?)$", re.IGNORECASE)


def _page_path(path: str) -> str:
    """The path that names a page, with a trailing slash or a default index file dropped."""
    return _INDEX_PAGE.sub("", path).rstrip("/")


def _internal_pages(url: str, links: list[str]) -> set[str]:
    """Other pages on the same site the homepage links to. Each page counts once however its
    link is written (/about, /about/, https://www.site.com/about). Same-page jumps like #top or
    #services and links back to the homepage aren't other pages, so they don't count. Nor do links
    to files: a photo gallery linking each full size photo (/uploads/1.jpg) isn't linking to pages."""
    home = urlparse(url)
    home_key = (_page_path(home.path), home.query)
    pages = set()
    for link in links:
        joined = _join(url, link)
        if joined is None:
            continue  # a broken link in the site's HTML isn't a page, and mustn't stop the check
        full = urlparse(joined)
        if not _same_site(url, full.geturl()) or _is_file_link(full.geturl()):
            continue
        key = (_page_path(full.path), full.query)
        if key != home_key:
            pages.add(f"{key[0]}?{key[1]}" if key[1] else key[0])
    return pages


# What a page link can answer with and still be a page. "" is a server that names no type.
_PAGE_TYPES = {"", "text/html", "application/xhtml+xml"}


def _is_page_type(kinds: list) -> bool:
    """True unless the server said the address is a file (application/pdf, image/jpeg, ...)."""
    return not kinds or kinds[-1] in _PAGE_TYPES


def _is_html_page(body: str) -> bool:
    """True when a fetched "file" is really a web page. Many site builders and single-page
    apps answer every unknown address with their homepage and status 200 (a soft 404), so
    /robots.txt, /sitemap.xml and /llms.txt look found when they don't exist."""
    head = body.lstrip("\ufeff \t\r\n")[:500].lower()
    return head.startswith(("<!doctype html", "<html")) or (head.startswith("<") and ("<head" in head or "<body" in head))


def _file_found(status: int, body: str, empty_ok: bool = False) -> bool:
    """True when a file really exists. Some hosts answer a missing file with 200 and an empty body,
    and an empty sitemap.xml or llms.txt tells AI nothing, so blank only counts when `empty_ok`
    (an empty robots.txt is valid and lets every crawler in)."""
    if not empty_ok and not body.strip("\ufeff \t\r\n"):
        return False
    return status == 200 and not _is_html_page(body)


# Links to files, not pages. Reading a photo or a Word file as a page turns its bytes into garbage
# "text" in the onboarding facts and uses up a page slot meant for a real page.
NOT_PAGES = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".bmp", ".tif", ".tiff",
             ".ico", ".heic", ".zip", ".rar", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".ppt", ".pptx",
             ".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a")



def _is_file_link(url: str) -> bool:
    """True for a link to a photo, document or media file rather than a page."""
    return urlparse(url).path.lower().endswith(NOT_PAGES)


PRIORITY_WORDS = ["about", "service", "pricing", "price", "faq", "contact", "team", "areas", "special", "offer"]


def _landed_url(url: str, landed: list) -> str:
    """The address a homepage really loaded from. A site often redirects to another domain
    (joesac.com to joesheatingandair.com) or from http to https. Its links, FAQ page and
    https all belong to where it landed, not to what was typed."""
    final = landed[-1] if landed else ""
    return final if final and urlparse(final).scheme in ("http", "https") and urlparse(final).hostname else url


def _with_www(url: str) -> str:
    p = urlparse(url)
    return p._replace(netloc="www." + p.netloc).geturl()


def _www_worth_trying(url: str, status: int) -> bool:
    """True when the homepage failed to connect (status 0) or its bare name doesn't resolve at all,
    and the address is a plain name without www. A name that resolves to a private address stays
    blocked, and an HTTP error (404, 500) means the site is there, so neither is retried."""
    host = (urlparse(url).hostname or "").lower()
    if not host or host.startswith("www.") or "." not in host or urlparse(url).port:
        return False
    try:
        ipaddress.ip_address(host)
        return False  # an IP address has no www. form
    except ValueError:
        pass
    if status == 0:
        return True
    if status != BLOCKED:
        return False
    try:
        socket.getaddrinfo(host, None)
        return False  # it resolves, so it was blocked for pointing somewhere private
    except (socket.gaierror, UnicodeError, ValueError):
        return True


def _with_scheme(url: str) -> str:
    """Address with a lowercase http(s):// in front. Phones capitalize the first letter, so a
    visitor can type "Https://joesac.com". Fetching still works, but with no redirect the page
    lands on that same spelling, and "Https" must still count as https."""
    scheme = urlparse(url).scheme
    if not scheme:
        return "https://" + url
    return scheme.lower() + url[len(scheme):]


def _fetch_home(url: str) -> tuple[str, int, str]:
    """The address a homepage was really read from, its status and its HTML ("" if it never loaded).
    The free check and onboarding both read the homepage through here, so a site the free check
    could open (only on http://, or only on www.) can also be set up as a client."""
    url = _with_scheme(url)

    landed = []
    status, html = _fetch(url, landed=landed)
    if not html and status == 0 and url.startswith("https://"):
        # Some small business sites have no working https (no certificate, or a broken one).
        # The free check adds https:// to a bare address, so try http:// once before giving up.
        # The report then says honestly that the site isn't secure.
        http_url = "http://" + url[len("https://"):]
        landed = []
        http_status, http_html = _fetch(http_url, landed=landed)
        if http_html:
            url, status, html = http_url, http_status, http_html
    if not html and _www_worth_trying(url, status):
        # Some sites only answer on www (the bare name has no DNS record, or nothing listening).
        # Visitors type the bare name ("joesac.com"), were told "We couldn't open that website",
        # and a browser wouldn't have helped them either. Try www. once before giving up.
        www_url = _with_www(url)
        landed_www = []
        www_status, www_html = _fetch(www_url, landed=landed_www)
        if www_html:
            url, status, html, landed = www_url, www_status, www_html, landed_www
    if not html:
        return url, status, ""
    return _landed_url(url, landed), status, html


def crawl(url: str, max_pages: int = 8) -> list[dict]:
    """Homepage plus the most useful internal pages, as plain text. Used for onboarding."""
    url, _, html = _fetch_home(_with_scheme(url))
    if not html:
        return []
    home = _PageParser()
    home.feed(html)
    pages = [{"url": url, "title": home.title, "text": " ".join(home.text_parts)}]

    # Each page is read once however its link is written (/about, /about/, https://www.site.com/about,
    # http://site.com/about), and a link back to the homepage isn't another page. Otherwise one page
    # took several of the 8 slots and pages like Services and Contact were never read.
    def page_key(u):
        p = urlparse(u)
        return _site_host(u), _page_path(p.path), p.query

    seen = {page_key(url)}
    candidates = []
    for link in home.links:
        full = _join(url, link)
        if full is None:
            continue
        full = full.split("#")[0].rstrip("/")
        if not _same_site(url, full) or _is_file_link(full) or page_key(full) in seen:
            continue
        seen.add(page_key(full))
        candidates.append(full)
    # Look for the words in the page's own path, not the whole address. A business name like
    # abcservices.com or teamroofing.com holds "service" or "team", so every link matched, the sort
    # did nothing, and About, FAQ and Contact could fall past the 8 pages read.
    def is_priority(u):
        p = urlparse(u)
        return any(w in f"{p.path}?{p.query}".lower() for w in PRIORITY_WORDS)

    candidates.sort(key=lambda u: not is_priority(u))

    # A link with no file ending can still serve a file (/menu sending a PDF, /photo?id=3 a JPEG).
    # Its bytes read as garbage "text" in the facts drafts quote, so only real pages are kept.
    # A link that is broken (404) or serves a file gives its slot to the next link. Before, it used
    # one of the 8 slots, so a site with a dead "Specials" link and a PDF menu read 2 fewer pages.
    # Tries are capped at twice the slots, so a site full of dead links can't keep onboarding waiting.
    for link in candidates[: 2 * (max_pages - 1)]:
        if len(pages) >= max_pages:
            break
        kinds = []
        _, page_html = _fetch(link, kinds=kinds)
        if not page_html or not _is_page_type(kinds):
            continue
        p = _PageParser()
        p.feed(page_html)
        pages.append({"url": link, "title": p.title, "text": " ".join(p.text_parts)})
    return pages


_MAY_TITLE_FAQ = re.compile(r"faq|question|frequently", re.IGNORECASE)


def _short_h2_list(h2: list[str], keep: int = 15) -> list[str]:
    """The first `keep` h2 headings, plus up to 3 later ones that may title an FAQ section. FAQs
    usually sit near the bottom of a long homepage, and page builders put every section and card
    title in an h2, so a "Frequently Asked Questions" heading past the 15th was cut off and the free
    check told the owner to add an FAQ they already have. geo.score decides which ones really count."""
    return h2[:keep] + [h for h in h2[keep:] if _MAY_TITLE_FAQ.search(h)][:3]


_FAQ_PATH_WORDS = ("faq", "frequently-asked", "questions")
# A page named for its FAQ: /faq, /faqs, /faq.html, /frequently-asked-questions, /common-questions.
_FAQ_PAGE_NAME = re.compile(r"^(?:faqs?|frequently-asked(?:-questions?)?|(?:common-|customer-)?questions)(?:\.\w+)?$|^faqs?[-_]",
                            re.IGNORECASE)


def _faq_link(url: str, links: list[str]) -> str | None:
    """The homepage's link to its FAQ page, or None. Any same-site page link with "faq" or
    "questions" in its path may be one, but a link whose own page name is the FAQ (/faq,
    /frequently-asked-questions) wins over one that only holds the word, like a blog post
    "/blog/5-questions-to-ask-your-dentist". Before, the first such link won, so a blog post
    listed above the real /faq was read as the FAQ page and the owner was told it had no questions."""
    first = None
    for link in links:
        full = _join(url, link)
        if full is None or not _same_site(url, full) or _is_file_link(full):
            continue
        path = urlparse(full).path.lower()
        if not any(w in path for w in _FAQ_PATH_WORDS):
            continue
        name = _page_path(path).rsplit("/", 1)[-1]
        if _FAQ_PAGE_NAME.search(name):
            return full
        first = first or full
    return first


def audit(url: str) -> dict:
    if not url:
        return {"error": "Client has no website yet. Recommend building one before SEO work."}
    url, status, html = _fetch_home(url)
    if not html:
        if status == BLOCKED:
            return {"url": url, "error": "That isn't a public website address, so it wasn't checked."}
        return {"url": url, "error": f"Could not load the homepage (status {status})."}

    p = _PageParser()
    p.feed(html)
    text = " ".join(p.text_parts)
    internal = _internal_pages(url, p.links)

    # Many sites keep the FAQ on its own page. Follow the first internal link that looks like one.
    # A link to a file (faq.pdf) isn't a page. Read as HTML it has no questions, and the owner
    # would be told their FAQ page has none.
    faq_page = None
    faq_link = _faq_link(url, p.links)
    if faq_link:
        faq_status, faq_html = _fetch(faq_link)
        fp = _PageParser()
        fp.feed(faq_html)
        faq_page = {"url": faq_link, "found": faq_status == 200, "questions": len(set(fp.questions)),
                    "faq_schema": "FAQPage" in _page_schema_types(fp)}

    # Many site builders answer a missing file with their homepage and status 200 (a soft 404).
    # That page isn't the file, so it must not count as found.
    robots_status, robots = _fetch(urljoin(url, "/robots.txt"))
    robots_found = _file_found(robots_status, robots, empty_ok=True)
    if not robots_found:
        robots = ""
    sitemap_found = _file_found(*_fetch(urljoin(url, "/sitemap.xml")))
    if not sitemap_found and robots_found:
        # Many sites keep the sitemap somewhere else (sitemap_index.xml, wp-sitemap.xml, ...) and
        # say where in robots.txt. The first one listed can be a leftover from an old plugin, so
        # check up to 3 different ones before calling the sitemap missing.
        for listed in list(dict.fromkeys(_robots_sitemaps(robots)))[:3]:
            if _file_found(*_fetch(listed)):
                sitemap_found = True
                break
    llms_found = _file_found(*_fetch(urljoin(url, "/llms.txt")))

    return {
        "url": url,
        "status": status,
        "https": urlparse(url).scheme.lower() == "https",
        "title": p.title,
        "title_length": len(p.title),
        "meta_description": p.meta.get("description", ""),
        "meta_description_length": len(p.meta.get("description", "")),
        "has_viewport_meta": "viewport" in p.meta,
        "canonical": p.meta.get("canonical", ""),
        "open_graph_title": p.meta.get("og:title", ""),
        "h1": p.headings["h1"][:5],
        "h2": _short_h2_list(p.headings["h2"]),
        "word_count": len(text.split()),
        "images": p.images,
        "images_missing_alt": p.images_missing_alt,
        "internal_links": len(internal),
        "schema_types": _page_schema_types(p),
        "homepage_questions": len(set(p.questions)),
        "faq_page": faq_page,
        "robots_txt_found": robots_found,
        "ai_crawlers_blocked": _blocked_ai_crawlers(robots) if robots_found else [],
        "sitemap_found": sitemap_found,
        "llms_txt_found": llms_found,
        "visible_text_sample": text[:3000],
    }
