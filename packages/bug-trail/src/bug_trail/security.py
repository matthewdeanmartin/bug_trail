"""
Keep web pages the developer happens to visit away from the log viewer.

The viewer has no login: it relies on listening on localhost. But a browser will send requests to
localhost on behalf of any site, so every request is checked here.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Log messages are untrusted text. If one ever got into a page unescaped, this stops it running or
# loading anything: only the viewer's own files are allowed, and no inline scripts or styles.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self'",
        "font-src 'self'",
        "connect-src 'self'",
        "form-action 'self'",
        "base-uri 'none'",
        "frame-ancestors 'none'",
    ]
)

SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    # Not no-referrer: browsers would then send "Origin: null" with our own forms.
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def host_name(host_header: str) -> str:
    """
    The host without its port, in lower case. Empty if malformed.

    >>> host_name("LocalHost:7890")
    'localhost'
    >>> host_name("[::1]:7890")
    '::1'
    """
    try:
        return urlsplit(f"//{host_header}").hostname or ""
    except ValueError:
        return ""


def is_allowed_host(host_header: str, extra_hosts: Iterable[str]) -> bool:
    """
    Refuse unknown names, which stops DNS rebinding: a site pointing its own name at 127.0.0.1.
    IP addresses are fine, because that attack needs a name.
    """
    name = host_name(host_header)
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    known = {"localhost", socket.gethostname().lower()}
    return name in known or name in {extra.lower() for extra in extra_hosts}


def is_same_origin(headers: Headers) -> bool:
    """
    Did one of our own pages send this? Browsers send Origin with every cross-site POST, so a request
    without one comes from a tool such as curl.
    """
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    origin = headers.get("origin")
    if origin is None:
        return True
    # Compare without the scheme: a proxy may add HTTPS.
    return urlsplit(origin).netloc.lower() == headers.get("host", "").lower()


class SecurityMiddleware:
    """Check the Host and Origin of requests and add security headers to responses"""

    def __init__(self, app: ASGIApp, extra_hosts: list[str]) -> None:
        self.app = app
        # Shared with the app's state, which is filled in later.
        self.extra_hosts = extra_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(SECURITY_HEADERS)
            await send(message)

        headers = Headers(scope=scope)
        app = self.app
        if not is_allowed_host(headers.get("host", ""), self.extra_hosts):
            app = PlainTextResponse(
                "Unknown host name. To use it, start with: bug_trail start --allowed-host NAME",
                status_code=400,
            )
        elif scope["method"] not in SAFE_METHODS and not is_same_origin(headers):
            app = PlainTextResponse(
                "Refused: this request came from another site.", status_code=403
            )
        await app(scope, receive, send_with_headers)
