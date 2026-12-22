"""core/tasks/web.py — reading a web page or a PDF in full.

A search result is a snippet, and a report written from snippets is a report
about headlines. This fetches the page itself and reduces it to its text: the
title, the headings and the paragraphs, without scripts, menus or footers.

fetch_document() returns the text itself — the research runner keeps it, so a
quote a model attributes to a page can be checked against what the page said.
fetch_page() is the tool's answer: the same text, cut to size and wrapped as
untrusted content (core/outcome.py).

PUBLIC ADDRESSES ONLY
    The URL comes from a model that has been reading pages written by strangers.
    A page can tell it to "fetch http://192.168.1.1/admin" — the user's router —
    or a service on the user's own machine, and the result would land in the
    agent's context. So every address, and every redirect along the way, is
    resolved first and refused if it points at a loopback, private, link-local
    or otherwise non-public network. Redirects are followed by hand for exactly
    that reason: a public page that redirects inward is still inward.

    It is a boundary, not a sandbox: a hostname that resolves differently the
    second time it is looked up could still slip through. It closes the easy
    and the accidental case, which is the one that happens.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from core import outcome

_MAX_BYTES = 6_000_000          # a page larger than this is not an article
_MAX_PDF_BYTES = 20_000_000
_MAX_REDIRECTS = 4
_TIMEOUT = 20
_TOTAL_SECONDS = 45             # per page, redirects and download together
_MAX_LINKS = 1000
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_tls = threading.local()        # is the connect guard active on this thread?
_guard_state = None             # None = not tried, True = installed, False = unavailable
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class Refused(ValueError):
    """The address may not be fetched."""


class FetchError(RuntimeError):
    """The address was allowed, but nothing readable came back."""


def _blocked_ip(ip) -> bool:
    """True for anything that is not an ordinary public address.

    `not is_global` rather than a list of private ranges: the list missed
    100.64.0.0/10 (carrier-grade NAT, and where Tailscale lives). An IPv6
    address that wraps an IPv4 one (::ffff:a.b.c.d, 6to4, Teredo, NAT64) is
    judged by the address inside it."""
    if isinstance(ip, str):
        ip = ipaddress.ip_address(ip.split("%")[0])
    if ip.version == 6:
        inner = [ip.ipv4_mapped, ip.sixtofour]
        if ip.teredo:
            inner.append(ip.teredo[1])
        if ip in _NAT64:
            inner.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
        if any(i is not None and _blocked_ip(i) for i in inner):
            return True
    return (not ip.is_global) or ip.is_multicast


def _install_guard() -> bool:
    """Make the CONNECT itself refuse non-public addresses.

    check_url resolves a name and requests resolves it again a moment later; a
    hostname that answers "public" the first time and "127.0.0.1" the second
    (DNS rebinding) would slip between the two. Here the address that was
    checked is the address that is connected to, and the hostname is still
    used for TLS, so certificates keep verifying. Active only on threads that
    set _tls.on (fetch_document), and skipped when a proxy is configured —
    then the connection goes to the proxy, which is the proxy's job to police."""
    global _guard_state
    if _guard_state is not None:
        return _guard_state
    try:
        import requests
        from urllib3.util import connection as _conn

        if requests.utils.getproxies():
            _guard_state = False
            return False
        original = _conn.create_connection

        def guarded(address, *args, **kwargs):
            if not getattr(_tls, "on", False):
                return original(address, *args, **kwargs)
            host, port = address
            infos = socket.getaddrinfo(str(host).strip("[]"), port, 0, socket.SOCK_STREAM)
            ips = list(dict.fromkeys(info[4][0] for info in infos))
            for ip in ips:
                if _blocked_ip(ip):
                    raise Refused(f"'{host}' points at a local or private network address")
            last = None
            for ip in ips:
                try:
                    return original((ip, port), *args, **kwargs)
                except OSError as e:
                    last = e
            raise last or OSError(f"could not connect to {host}")

        _conn.create_connection = guarded
        _guard_state = True
    except Exception as e:          # no requests/urllib3 here: fall back to check_url alone
        print(f"[Tasks] connect guard unavailable ({type(e).__name__}); address check only")
        _guard_state = False
    return _guard_state


def check_url(url: str) -> str:
    """The URL if it may be fetched; raises Refused with a reason otherwise."""
    url = str(url or "").strip()
    parts = urlparse(url)
    if parts.scheme not in ("http", "https"):
        raise Refused("only http and https addresses can be read")
    host = parts.hostname
    if not host:
        raise Refused("the address has no host")
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except socket.gaierror:
        raise Refused(f"'{host}' does not resolve") from None
    for info in infos:
        if _blocked_ip(info[4][0]):
            raise Refused(f"'{host}' points at a local or private network address")
    return url


def _text_from_html(raw: bytes, encoding: str | None, base: str = "") -> tuple[str, str, list]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser", from_encoding=encoding)
    # Every address the page itself offers. The research tools may only follow
    # an address that came from somewhere (see core/tasks/tools.py), so what a
    # page links to has to be recorded before the menus are stripped out.
    links = []
    for a in soup.find_all("a", href=True):
        href = urljoin(base, str(a["href"]).strip())
        if href.lower().startswith(("http://", "https://")):
            links.append(href)
        if len(links) >= _MAX_LINKS:
            break
    title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:300]
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header",
                     "aside", "form", "iframe", "button"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    lines = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "td", "th", "pre", "blockquote"]):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            lines.append(f"\n## {text}")
        elif el.name == "li":
            lines.append(f"- {text}")
        else:
            lines.append(text)
    body = "\n".join(lines).strip()
    if len(body) < 200:                     # pages that are not built from <p>
        body = root.get_text("\n", strip=True)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return title, body, links


def _text_from_pdf(data: bytes) -> str:
    import pdfplumber

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
        fh.write(data)
        tmp = Path(fh.name)
    try:
        out = []
        with pdfplumber.open(str(tmp)) as pdf:
            for page in pdf.pages[:40]:
                out.append(page.extract_text() or "")
        return "\n\n".join(out).strip()
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def fetch_document(url: str) -> dict:
    """{"url": final address, "title", "text"}. Raises Refused or FetchError."""
    import requests

    current = check_url(url)
    resp = None
    deadline = time.monotonic() + _TOTAL_SECONDS
    _tls.on = _install_guard()
    try:
        for _ in range(_MAX_REDIRECTS + 1):
            if time.monotonic() > deadline:
                raise FetchError("the site took too long")
            resp = requests.get(current, headers={"User-Agent": _UA, "Accept-Language": "*"},
                                timeout=_TIMEOUT, allow_redirects=False, stream=True)
            if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
                nxt = resp.headers.get("Location")
                resp.close()
                if not nxt:
                    break
                current = check_url(urljoin(current, nxt))
                continue
            break
        else:
            raise FetchError("too many redirects")
    except (Refused, FetchError):
        _tls.on = False
        raise
    except Exception as e:
        _tls.on = False
        if isinstance(e.__cause__, Refused) or isinstance(getattr(e, "args", [None])[0], Refused):
            raise FetchError("that address points at a local or private network") from None
        raise FetchError(f"could not load the page ({type(e).__name__})") from None
    _tls.on = False             # connecting is over; reading uses the open socket

    if resp.status_code >= 400:
        resp.close()
        raise FetchError(f"the site answered {resp.status_code}")

    ctype = (resp.headers.get("Content-Type") or "").lower()
    limit = _MAX_PDF_BYTES if "pdf" in ctype or current.lower().endswith(".pdf") else _MAX_BYTES
    chunks, size = [], 0
    try:
        for chunk in resp.iter_content(65536):
            if time.monotonic() > deadline:
                raise FetchError("the download took too long")
            size += len(chunk)
            if size > limit:
                break
            chunks.append(chunk)
    except FetchError:
        raise
    except Exception as e:
        raise FetchError(f"the download broke off ({type(e).__name__})") from None
    finally:
        resp.close()
        _tls.on = False
    data = b"".join(chunks)

    links: list = []
    try:
        if "pdf" in ctype or data[:5] == b"%PDF-":
            title, body = "", _text_from_pdf(data)
        elif "html" in ctype or b"<html" in data[:2000].lower():
            title, body, links = _text_from_html(data, resp.encoding, current)
        elif ctype.startswith("text/") or "json" in ctype or "xml" in ctype:
            title, body = "", data.decode(resp.encoding or "utf-8", errors="replace")
        else:
            raise FetchError(f"not a readable page ({ctype or 'unknown type'})")
    except FetchError:
        raise
    except Exception as e:
        raise FetchError(f"could not read the content ({type(e).__name__})") from None

    body = body.strip()
    if not body:
        raise FetchError("the page has no readable text (it may need a browser)")
    return {"url": current, "title": title, "text": body, "links": links}


def format_page(doc: dict, max_chars: int = 15_000) -> str:
    max_chars = max(2_000, min(40_000, int(max_chars or 15_000)))
    body = doc["text"]
    text = f"URL: {doc['url']}\nTITLE: {doc.get('title') or ''}\n\n{body[:max_chars]}"
    if len(body) > max_chars:
        text += f"\n\n[page truncated at {max_chars} of {len(body)} characters]"
    return outcome.untrusted("web", text)


def fetch_page(url: str, max_chars: int = 15_000) -> str:
    try:
        return format_page(fetch_document(url), max_chars)
    except (Refused, FetchError) as e:
        return outcome.failed("fetch_page", str(e), url=url)
