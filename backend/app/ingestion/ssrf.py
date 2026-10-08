"""SSRF guards for URL ingestion.

Only http/https are allowed. The host is resolved and every resulting address is
rejected if it is not globally routable — private, loopback, link-local, CGNAT,
and IPv4-mapped forms of those ranges included. Redirect targets are checked
the same way, because a public URL can bounce to an internal one.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.ingestion.exceptions import UnsafeURLError

_ALLOWED_SCHEMES = {"http", "https"}


def validate_url(url: str) -> None:
    """Raise UnsafeURLError if this URL must not be fetched."""
    parsed = urlparse(url)
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise UnsafeURLError("Only http and https URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeURLError("URLs with credentials are not allowed")
    host = parsed.hostname
    if not host:
        raise UnsafeURLError("URL is missing a host")
    _assert_public_host(host)


def _assert_public_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Could not resolve host {host!r}") from exc
    if not infos:
        raise UnsafeURLError(f"Could not resolve host {host!r}")

    for info in infos:
        address = info[4][0]
        if _is_blocked_ip(ipaddress.ip_address(address)):
            raise UnsafeURLError("URL targets a private or reserved address")


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not ip.is_global
