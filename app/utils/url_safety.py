"""Validate URLs before an HTTP fetcher attempts to access them.

This check is only a preflight and does not prevent DNS rebinding. The HTTP
fetcher must pin/enforce a validated destination IP during connection
establishment, verify the actual peer address, and independently validate
every redirect before following it. DNS and resolver-data failures fail closed.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import SplitResult, urlsplit


class UnsafeURLError(ValueError):
    """Shared base exception for URLs that cannot safely be fetched."""


class InvalidURL(UnsafeURLError):
    """Raised when a URL is malformed or uses an unsupported scheme."""


class UnsafeURL(UnsafeURLError):
    """Raised when a URL targets a local or non-public network address."""


class DNSResolutionError(UnsafeURLError):
    """Raised when DNS resolution fails or returns malformed data."""


# Backward-compatible name retained for callers of the earlier interface.
URLSafetyError = UnsafeURLError


_LOCAL_HOSTNAMES = {
    "localhost", "localhost.localdomain", "localhost4", "localhost4.localdomain4",
    "localhost6", "localhost6.localdomain6", "ip6-localhost", "ip6-loopback",
}
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_NUMERIC_LABEL = re.compile(r"(?:[0-9]+|0x[0-9a-f]+)\Z", re.IGNORECASE)


def _canonicalize_hostname(hostname: str) -> str:
    """Return a strict lowercase ASCII hostname or raise :class:`InvalidURL`."""
    if not hostname or "%" in hostname:
        # Percent escapes are ambiguous between URL parsers; this also blocks
        # IPv6 zone identifiers (which are never appropriate for this fetcher).
        raise InvalidURL("Hostname is empty or contains a percent escape/zone identifier")

    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None:
        return str(address)

    # A colon indicates an IPv6-like value. Invalid forms must not be treated
    # as DNS names. Numeric dotted/hex forms are also rejected unless they
    # parsed above as a canonical IP, avoiding alternate IPv4 interpretations.
    if ":" in hostname:
        raise InvalidURL("Malformed IP address")
    stripped = hostname[:-1] if hostname.endswith(".") else hostname
    if not stripped or len(stripped) > 253:
        raise InvalidURL("Malformed hostname length")

    try:
        ascii_name = stripped.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise InvalidURL(f"Malformed internationalized hostname: {exc}") from exc

    labels = ascii_name.split(".")
    if any(not _DNS_LABEL.fullmatch(label) for label in labels):
        raise InvalidURL("Hostname contains an invalid DNS label")
    if all(_NUMERIC_LABEL.fullmatch(label) for label in labels):
        raise InvalidURL("Non-canonical numeric IP address is not allowed")
    return ascii_name


def _parse_url(url: str) -> tuple[SplitResult, str, int | None]:
    """Parse URL structure and return parsed URL, canonical host, and port."""
    if not isinstance(url, str) or not url:
        raise InvalidURL("URL must be a non-empty string")
    if any(character.isspace() or ord(character) < 0x20 or ord(character) == 0x7F for character in url):
        raise InvalidURL("URL must not contain whitespace or control characters")

    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise InvalidURL(f"Malformed URL: {exc}") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise InvalidURL("Only HTTP and HTTPS URLs are supported")
    if not parsed.netloc or hostname is None:
        raise InvalidURL("URL must include a hostname")
    if parsed.username is not None or parsed.password is not None:
        raise InvalidURL("URLs containing user information are not supported")
    if not hostname:
        raise InvalidURL("URL must include a hostname")
    if port == 0:
        raise InvalidURL("Port 0 is not allowed")
    # urlsplit treats an explicit empty port as if no port were supplied.
    if parsed.netloc.endswith(":"):
        raise InvalidURL("Port must contain a value")

    return parsed, _canonicalize_hostname(hostname), port


def _validate_address(address: str) -> None:
    """Reject addresses that are not globally routable unicast addresses."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError as exc:
        raise UnsafeURL(f"Invalid or scoped IP address: {address!r}") from exc

    if isinstance(ip, ipaddress.IPv6Address) and ip.scope_id is not None:
        raise UnsafeURL("Scoped IPv6 addresses are not allowed")
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        _validate_address(str(mapped))
    # Some Python versions report multicast ranges as global, so check explicitly.
    if ip.is_multicast or not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
        raise UnsafeURL(f"URL resolves to a non-public IP address: {ip}")


def _resolver_address(result: object, hostname: str) -> str:
    """Extract a numeric address from one getaddrinfo result, failing closed."""
    try:
        if not isinstance(result, (tuple, list)) or len(result) < 5:
            raise ValueError("expected a five-field getaddrinfo result")
        sockaddr = result[4]
        if not isinstance(sockaddr, (tuple, list)) or not sockaddr:
            raise ValueError("expected a non-empty socket address")
        address = sockaddr[0]
        if not isinstance(address, str):
            raise ValueError("address must be a string")
        ipaddress.ip_address(address)
        return address
    except (IndexError, TypeError, ValueError) as exc:
        raise DNSResolutionError(f"Resolver returned malformed data for {hostname!r}: {exc}") from exc


def check_url(url: str) -> None:
    """Raise an :class:`UnsafeURLError` subtype unless ``url`` is safe.

    Only HTTP(S) URLs with a strict, canonical hostname resolving exclusively
    to globally routable addresses are accepted. Literal IPv4 and IPv6
    addresses are checked directly. Every DNS result is checked.

    This preflight does not prevent DNS rebinding. An HTTP fetcher must enforce
    the validated destination IP during connection establishment, verify the
    actual peer address, and independently validate every redirect before
    following it.

    Raises:
        InvalidURL: The URL syntax, hostname, port, or scheme is invalid.
        UnsafeURL: The host is local, scoped, or resolves to a non-public IP.
        DNSResolutionError: DNS lookup fails, is empty, or returns malformed data.
    """
    parsed, hostname, port = _parse_url(url)
    if hostname in _LOCAL_HOSTNAMES or hostname.endswith(".localhost"):
        raise UnsafeURL("Localhost names are not allowed")

    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        literal = None
    if literal is not None:
        _validate_address(str(literal))
        return

    service = port if port is not None else (443 if parsed.scheme.lower() == "https" else 80)
    try:
        results = socket.getaddrinfo(hostname, service, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise DNSResolutionError(f"Could not resolve hostname {hostname!r}: {exc}") from exc

    if not results:
        raise DNSResolutionError(f"Hostname {hostname!r} resolved to no addresses")
    if not isinstance(results, (tuple, list)):
        raise DNSResolutionError(f"Resolver returned malformed data for {hostname!r}: expected a sequence")
    for result in results:
        address = _resolver_address(result, hostname)
        _validate_address(address)
