"""The verifier's own page fetcher. It carries the A2 `fetch_article` guardrails and adds the two the assignment asks for:

  * http(s) only, no credentials in the URL, only ports 80 and 443
  * a timeout (per request and for the whole fetch) and a size limit
  * the hostname is RESOLVED and the IP address itself is checked: loopback, private, link-local (so the cloud
    metadata address 169.254.169.254), carrier-grade NAT, multicast, reserved, unspecified; IPv6 included
    (::1, fc00::/7, fe80::/10) and IPv6 forms that wrap an IPv4 address (::ffff:a.b.c.d, 6to4, Teredo)
  * the request is pinned to the address that was checked, so a hostile DNS server cannot answer differently
    the second time
  * every redirect hop goes through the same check again, with a cap on hops
A URL that fails a check never produces a request. The caller counts one fetch per request actually sent
(redirect hops included), through `on_request`.
"""
import ipaddress
import re
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

_OK_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "text/markdown", "application/xml", "text/xml")
_SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "canvas", "head", "nav", "footer", "aside", "form", "button"}
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table", "section", "article", "main", "blockquote", "pre"}


class GuardError(Exception):
    """The URL was refused by policy before any request was sent."""


class PageError(Exception):
    """A permanent problem with this one page (404, wrong content type, too large...)."""


class PageTransient(Exception):
    """A network problem that might clear (timeout, reset, 5xx, DNS)."""


class OutOfFetches(Exception):
    """The fetch budget is spent. The caller stops with a partial result."""


@dataclass(frozen=True)
class Policy:
    allowed_ports: tuple[int, ...] = (80, 443)
    timeout_seconds: float = 10.0
    total_timeout_seconds: float = 20.0
    max_bytes: int = 2_000_000
    max_redirects: int = 3
    user_agent: str = "relay-verifier/1.0 (course project; fact-checks cited sources)"


@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str
    port: int
    ip: str


def ip_is_blocked(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return ip_is_blocked(str(ip.ipv4_mapped))
        if ip.sixtofour:
            return ip_is_blocked(str(ip.sixtofour))
        if ip.teredo:
            return True
    return (not ip.is_global) or ip.is_multicast or ip.is_loopback or ip.is_link_local or ip.is_private or ip.is_unspecified or ip.is_reserved


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise PageTransient(f"DNS lookup failed for {host}: {e}") from e
    return list(dict.fromkeys(i[4][0] for i in infos))


def check_url(url: str, policy: Policy, resolver: Callable[[str, int], list[str]] = system_resolver) -> Target:
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        raise GuardError("empty or oversized URL")
    if any(ord(c) < 0x21 or ord(c) == 0x7F for c in url):
        raise GuardError("URL contains whitespace or control characters")
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError as e:
        raise GuardError(f"malformed URL ({e})") from e
    scheme = p.scheme.lower()
    if scheme not in ("http", "https"):
        raise GuardError(f"scheme '{scheme or '(none)'}' is not allowed (only http and https)")
    if p.username is not None or p.password is not None:
        raise GuardError("URLs with embedded credentials are not allowed")
    host = (p.hostname or "").lower().rstrip(".")
    if not host:
        raise GuardError("URL has no host")
    port = port or (443 if scheme == "https" else 80)
    if port not in policy.allowed_ports:
        raise GuardError(f"port {port} is not allowed")
    addrs = resolver(host, port)
    if not addrs:
        raise PageTransient(f"DNS returned no addresses for {host}")
    for a in addrs:  # the IP itself, not the text of the URL: "localhost" and "0x7f.1" are caught here
        if ip_is_blocked(a):
            raise GuardError(f"host '{host}' resolves to a non-public address ({a}); refusing to connect")
    return Target(url=url, scheme=scheme, host=host, port=port, ip=addrs[0])


def _pinned(t: Target) -> tuple[str, dict, dict]:
    p = urlsplit(t.url)
    ip = f"[{t.ip}]" if ":" in t.ip else t.ip
    default = 443 if t.scheme == "https" else 80
    netloc = ip if t.port == default else f"{ip}:{t.port}"
    path = (p.path or "/") + (("?" + p.query) if p.query else "")
    host_header = t.host if t.port == default else f"{t.host}:{t.port}"
    return f"{t.scheme}://{netloc}{path}", {"Host": host_header}, {"sni_hostname": t.host}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Markup, scripts and styles are discarded; what is left is inert text."""
    p = _Text()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 - html.parser can choke on pathological input
        pass
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def fetch_page(url: str, policy: Policy = Policy(), *, on_request: Callable[[], None] = lambda: None,
               resolver: Callable[[str, int], list[str]] = system_resolver, transport: httpx.BaseTransport | None = None) -> dict:
    """Returns {"final_url", "text", "bytes", "requests"}. Raises GuardError, PageError, PageTransient or OutOfFetches.
    `on_request` runs just before each request that is really sent (so a refused URL costs no fetch) and may raise OutOfFetches."""
    deadline = time.monotonic() + policy.total_timeout_seconds
    current, sent = url, 0
    timeout = httpx.Timeout(policy.timeout_seconds, connect=policy.timeout_seconds)
    with httpx.Client(timeout=timeout, follow_redirects=False, verify=True, transport=transport) as client:
        for _hop in range(policy.max_redirects + 1):
            target = check_url(current, policy, resolver)  # validated BEFORE any request, on every hop
            on_request()
            sent += 1
            pinned_url, headers, ext = _pinned(target)
            headers.update({"User-Agent": policy.user_agent, "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8", "Accept-Encoding": "gzip"})
            try:
                with client.stream("GET", pinned_url, headers=headers, extensions=ext) as resp:
                    if resp.is_redirect:
                        loc = resp.headers.get("location")
                        if not loc:
                            raise PageError("redirect without a Location header")
                        current = urljoin(current, loc)
                        continue
                    if resp.status_code in (404, 410, 401, 403, 451):
                        raise PageError(f"HTTP {resp.status_code}")
                    if resp.status_code >= 400:
                        raise PageTransient(f"HTTP {resp.status_code}")
                    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                    if ctype and ctype not in _OK_TYPES:
                        raise PageError(f"content type '{ctype}' is not readable text")
                    declared = resp.headers.get("content-length")
                    if declared and declared.isdigit() and int(declared) > policy.max_bytes:
                        raise PageError(f"response too large ({declared} bytes)")
                    buf = bytearray()
                    for chunk in resp.iter_bytes():
                        buf += chunk
                        if len(buf) > policy.max_bytes:
                            raise PageError(f"response exceeded the {policy.max_bytes}-byte limit")
                        if time.monotonic() > deadline:
                            raise PageTransient("fetch exceeded the total time limit")
                    try:
                        raw = bytes(buf).decode(resp.charset_encoding or "utf-8", errors="replace")
                    except LookupError:
                        raw = bytes(buf).decode("utf-8", errors="replace")
                    text = raw if ctype.startswith("text/plain") else html_to_text(raw)
                    return {"final_url": current, "text": text, "bytes": len(buf), "requests": sent}
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise PageTransient(f"network problem ({type(e).__name__})") from e
            except httpx.InvalidURL as e:
                raise GuardError(f"invalid URL ({e})") from e
    raise GuardError(f"too many redirects (more than {policy.max_redirects})")
