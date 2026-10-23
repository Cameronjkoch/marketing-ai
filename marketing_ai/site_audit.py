"""Deterministic technical checks on a client's homepage.

These are facts we can measure without an LLM. The SEO agent gets them as
evidence so its recommendations point at real problems on the real site.
"""
import json
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

USER_AGENT = "Mozilla/5.0 (compatible; FDE-MarketingAI/1.0; site audit for a client)"
AI_CRAWLERS = ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "OAI-SearchBot"]


def _fetch(url: str, timeout: int = 15) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(2_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 0, ""


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self.meta = {}
        self.headings = {"h1": [], "h2": []}
        self.images = 0
        self.images_missing_alt = 0
        self.json_ld = []
        self.links = []
        self.text_parts = []
        self._stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._stack.append((tag, a))
        if tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "img":
            self.images += 1
            if not (a.get("alt") or "").strip():
                self.images_missing_alt += 1
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "link" and a.get("rel") == "canonical":
            self.meta["canonical"] = a.get("href", "")

    def handle_endtag(self, tag):
        while self._stack:
            if self._stack.pop()[0] == tag:
                break

    def handle_data(self, data):
        if not self._stack:
            return
        tag, attrs = self._stack[-1]
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.json_ld.append(data)
            return
        text = data.strip()
        open_tags = {t for t, _ in self._stack}
        if not text or open_tags & {"script", "style", "noscript"}:
            return
        if "title" in open_tags:
            self.title += text
            return
        for h in self.headings:  # text inside <h1><a>..</a></h1> still counts as the h1
            if h in open_tags:
                self.headings[h].append(text)
        self.text_parts.append(text)


def _schema_types(blocks: list[str]) -> list[str]:
    types = []
    for raw in blocks:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            types.append("invalid JSON-LD")
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and "@type" in item:
                t = item["@type"]
                types.extend(t if isinstance(t, list) else [t])
    return types


def _blocked_ai_crawlers(robots: str) -> list[str]:
    """Rough check for AI crawlers disallowed from the whole site."""
    blocked, agents, in_rules = [], [], False
    for line in robots.splitlines():
        key, _, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if in_rules:  # a new group starts
                agents, in_rules = [], False
            agents.append(value)
        elif key in ("disallow", "allow"):
            in_rules = True
            if key == "disallow" and value == "/":
                blocked += [bot for bot in AI_CRAWLERS if bot in agents or "*" in agents]
    return sorted(set(blocked))


PRIORITY_WORDS = ["about", "service", "pricing", "price", "faq", "contact", "team", "areas", "special", "offer"]


def crawl(url: str, max_pages: int = 8) -> list[dict]:
    """Homepage plus the most useful internal pages, as plain text. Used for onboarding."""
    if not urlparse(url).scheme:
        url = "https://" + url
    host = urlparse(url).netloc
    status, html = _fetch(url)
    if not html:
        return []
    home = _PageParser()
    home.feed(html)
    pages = [{"url": url, "title": home.title, "text": " ".join(home.text_parts)}]

    candidates = []
    for link in home.links:
        full = urljoin(url, link).split("#")[0].rstrip("/")
        parsed = urlparse(full)
        if parsed.netloc != host or full in candidates or full.rstrip("/") == url.rstrip("/"):
            continue
        if parsed.path.lower().endswith((".pdf", ".jpg", ".png", ".zip")):
            continue
        candidates.append(full)
    candidates.sort(key=lambda u: not any(w in u.lower() for w in PRIORITY_WORDS))

    for link in candidates[: max_pages - 1]:
        _, page_html = _fetch(link)
        if not page_html:
            continue
        p = _PageParser()
        p.feed(page_html)
        pages.append({"url": link, "title": p.title, "text": " ".join(p.text_parts)})
    return pages


def audit(url: str) -> dict:
    if not url:
        return {"error": "Client has no website yet. Recommend building one before SEO work."}
    if not urlparse(url).scheme:
        url = "https://" + url

    status, html = _fetch(url)
    if not html:
        return {"url": url, "error": f"Could not load the homepage (status {status})."}

    p = _PageParser()
    p.feed(html)
    text = " ".join(p.text_parts)
    host = urlparse(url).netloc
    internal = {l for l in p.links if urlparse(urljoin(url, l)).netloc == host}

    robots_status, robots = _fetch(urljoin(url, "/robots.txt"))
    sitemap_status, _ = _fetch(urljoin(url, "/sitemap.xml"))
    llms_status, _ = _fetch(urljoin(url, "/llms.txt"))

    return {
        "url": url,
        "status": status,
        "https": url.startswith("https://"),
        "title": p.title,
        "title_length": len(p.title),
        "meta_description": p.meta.get("description", ""),
        "meta_description_length": len(p.meta.get("description", "")),
        "has_viewport_meta": "viewport" in p.meta,
        "canonical": p.meta.get("canonical", ""),
        "open_graph_title": p.meta.get("og:title", ""),
        "h1": p.headings["h1"][:5],
        "h2": p.headings["h2"][:15],
        "word_count": len(text.split()),
        "images": p.images,
        "images_missing_alt": p.images_missing_alt,
        "internal_links": len(internal),
        "schema_types": _schema_types(p.json_ld),
        "robots_txt_found": robots_status == 200,
        "ai_crawlers_blocked": _blocked_ai_crawlers(robots) if robots_status == 200 else [],
        "sitemap_found": sitemap_status == 200,
        "llms_txt_found": llms_status == 200,
        "visible_text_sample": text[:3000],
    }
