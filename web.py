"""Safe page reading and OAuth endpoint probing. Shared by the agent (via tools.py) and the checker (guide.py),
so the checker sees exactly the text the agent saw."""
import html, ipaddress, re, socket, unicodedata
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit

import httpx

UA = {"User-Agent": "Mozilla/5.0 (compatible; oauth-ready/0.1)"}
MAX_BYTES = 4_000_000


def assert_public(url: str) -> None:
    """Refuse anything that is not a public http(s) host: URLs come from a model reading the open web."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not a public web URL: {url[:200]}")
    if parts.port not in (None, 80, 443):
        raise ValueError("non-standard port refused")
    # ponytail: DNS is checked here and resolved again by httpx (rebinding gap); pin the IP if this ever runs near private services
    for info in socket.getaddrinfo(parts.hostname, 443, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("private address refused")


def fetch(url: str) -> tuple[int, str, str]:
    """GET with every redirect hop re-checked. Returns (status, final_url, body)."""
    with httpx.Client(headers=UA, timeout=20, follow_redirects=False) as client:
        for _ in range(8):
            assert_public(url)
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return r.status_code, url, body.decode(r.encoding or "utf-8", "replace")
    raise ValueError("too many redirects")


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        elif tag in ("p", "li", "br", "div", "tr", "h1", "h2", "h3", "h4", "pre"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def to_text(body: str) -> str:
    if "<" in body[:2000] and re.search(r"<(html|body|div|!doctype)", body[:5000], re.I):
        p = _Text()
        p.feed(body)
        body = "".join(p.out)
    body = re.sub(r"[ \t\xa0]+", " ", html.unescape(body))
    return re.sub(r"\n\s*\n+", "\n", body).strip()


def read_page(url: str, find: str = "") -> str:
    status, final, body = fetch(url)
    text = to_text(body)
    head = f"HTTP {status} {final}\n"
    if find:
        spots, last = [], -10_000
        for m in re.finditer(re.escape(find), text, re.I):
            if m.start() - last > 900:
                spots.append(text[max(0, m.start() - 500): m.start() + 900])
                last = m.start()
            if len(spots) == 6:
                break
        return head + ("\n[...]\n".join(spots) or f"'{find}' does not appear in this page's text ({len(text)} chars).")
    more = f"\n[truncated: {len(text)} chars in total, use find= to search the rest]" if len(text) > 14_000 else ""
    return head + (text[:14_000] or "(no readable text: the page probably needs JavaScript or a login)") + more


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    return " ".join(re.sub(r"[^\w]+", " ", s).split())


def quote_on_page(quote: str, page_text: str) -> bool:
    q = norm(quote)
    return len(q) >= 15 and f" {q} " in f" {norm(page_text)} "


def nearest(quote: str, page_text: str, share: float = 0.75) -> str:
    """The passage of real page text closest to a quote the model misremembered, or "". The caller must judge it again."""
    want = Counter(w.lower() for w in re.findall(r"\w+", quote))
    n, spans = sum(want.values()), [(m.group().lower(), m.start(), m.end()) for m in re.finditer(r"\w+", page_text)]
    if n < 5 or len(spans) < n:
        return ""
    have, hits, best, at = Counter(), 0, 0, 0
    for i, (w, _, _) in enumerate(spans):
        have[w] += 1
        hits += have[w] <= want[w]
        if i >= n:
            old = spans[i - n][0]
            hits -= have[old] <= want[old]
            have[old] -= 1
        if hits > best:
            best, at = hits, max(0, i - n + 1)
    return " ".join(page_text[spans[at][1]: spans[at + n - 1][2]].split()) if best >= share * n else ""


def around(quote: str, page_text: str, chars: int = 500) -> str:
    """The passage a quote sits in, so a reader can tell what 'this' or 'the app' refers to."""
    words = re.findall(r"\w+", quote)[:8]
    m = re.search(r"[\W_]+".join(map(re.escape, words)), page_text, re.I) if words else None
    return page_text[max(0, m.start() - chars): m.end() + len(quote) + chars] if m else ""


def discovery(origin: str) -> dict | None:
    for path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration"):
        try:
            status, final, body = fetch(origin + path)
            import json
            doc = json.loads(body)
            if status == 200 and "authorization_endpoint" in doc:
                return {"url": final, **{k: doc.get(k) for k in (
                    "authorization_endpoint", "token_endpoint", "registration_endpoint",
                    "code_challenge_methods_supported", "client_id_metadata_document_supported")}}
        except Exception:
            continue
    return None


def probe_oauth(authorize_url: str = "", mcp_url: str = "") -> dict:
    """What an agent can learn with no account: does the endpoint answer, and what does the server advertise?
    Sends a deliberately invalid client ID. Never registers anything."""
    out = {}
    if authorize_url:
        q = urlencode({"client_id": "oauth-ready-invalid-probe", "response_type": "code", "state": "probe",
                       "redirect_uri": "https://example.com/callback"})
        base = authorize_url.split("?")[0]
        try:
            status, final, body = fetch(f"{base}?{q}")
            out["authorize"] = {"url": base, "status": status, "landed_on": urlsplit(final).hostname + urlsplit(final).path,
                                "text": to_text(body)[:400]}
        except Exception as e:
            out["authorize"] = {"url": base, "error": str(e)[:200]}
        s = urlsplit(base)
        out["discovery"] = discovery(f"{s.scheme}://{s.netloc}")
    if mcp_url:
        s = urlsplit(mcp_url)
        out["mcp_discovery"] = discovery(f"{s.scheme}://{s.netloc}")
    return out
