"""URL validation to defend against SSRF on user-supplied ``target_url``.

The website analyzer Lambda dereferences whatever URL the user submits. To
prevent the analyzer (or an AgentCore Browser session running with the
analyzer's credentials) from reaching cloud-internal endpoints — e.g. EC2
instance metadata, VPC-private services — we reject:

  * Non-HTTP(S) schemes
  * Hostnames that resolve to RFC1918 / loopback / link-local / IMDS ranges
  * Hostnames whose name itself targets a known metadata host

A workspace operator can add allow-listed hosts via ``SSRF_ALLOWED_HOSTS``
(comma-separated) for legitimate internal demos.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse


class UrlSecurityError(ValueError):
    """Raised when a URL fails the SSRF allowlist check."""


# Host names whose mere appearance is suspicious — rejected regardless of DNS.
_BLOCKED_HOSTNAMES: frozenset[str] = frozenset({
    "localhost",
    "metadata.google.internal",
    "metadata.aws",
    "169.254.169.254",
    "fd00:ec2::254",  # IPv6 IMDS
})


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _resolve_hostname(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resolve a hostname to all its IP addresses (IPv4 + IPv6).

    Returns an empty list on resolution failure — callers treat that as
    "unable to verify" and reject the URL.
    """
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return []
    addrs: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for info in infos:
        sockaddr = info[4]
        try:
            addrs.append(ipaddress.ip_address(sockaddr[0]))
        except ValueError:
            continue
    return addrs


def _allowlisted(host: str) -> bool:
    raw = os.environ.get("SSRF_ALLOWED_HOSTS", "")
    if not raw:
        return False
    allowed = {h.strip().lower() for h in raw.split(",") if h.strip()}
    return host.lower() in allowed


def validate_target_url(url: str) -> None:
    """Raise :class:`UrlSecurityError` if ``url`` would target a private host.

    Pydantic's ``HttpUrl`` already enforces the scheme and basic syntax. This
    function does the network-aware checks: hostname denylist, then DNS
    resolution against private IP ranges.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UrlSecurityError(f"Unsupported URL scheme: {parsed.scheme!r}")

    host = (parsed.hostname or "").lower()
    if not host:
        raise UrlSecurityError("URL has no host component")

    if host in _BLOCKED_HOSTNAMES:
        raise UrlSecurityError(f"Host {host!r} is denied")

    if _allowlisted(host):
        return

    # Reject literal IPs that fall inside denied ranges before the DNS lookup.
    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None
    if ip_literal is not None and _is_disallowed_ip(ip_literal):
        raise UrlSecurityError(f"Host {host!r} resolves to a non-routable address")

    # For DNS names, resolve and ensure no resolved address is private.
    if ip_literal is None:
        addrs = _resolve_hostname(host)
        if not addrs:
            raise UrlSecurityError(f"Could not resolve host {host!r}")
        for addr in addrs:
            if _is_disallowed_ip(addr):
                raise UrlSecurityError(
                    f"Host {host!r} resolves to a non-routable address ({addr})"
                )
