"""Tests for URL safety checks."""

import socket

import pytest

from app.utils.url_safety import (
    DNSResolutionError,
    InvalidURL,
    UnsafeURL,
    UnsafeURLError,
    URLSafetyError,
    check_url,
)


def _resolved(*addresses: str):
    return [
        (socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))
        for address in addresses
    ]


def test_exception_hierarchy_and_legacy_base_alias():
    assert issubclass(UnsafeURLError, ValueError)
    assert issubclass(InvalidURL, UnsafeURLError)
    assert issubclass(UnsafeURL, UnsafeURLError)
    assert issubclass(DNSResolutionError, UnsafeURLError)
    assert URLSafetyError is UnsafeURLError


def test_accepts_public_url_with_public_dns(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: _resolved("93.184.216.34"))
    assert check_url("https://example.com/path") is None


def test_accepts_unicode_hostname_after_idna_canonicalization(monkeypatch):
    calls = []

    def resolve(host, *args, **kwargs):
        calls.append(host)
        return _resolved("93.184.216.34")

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    assert check_url("https://bücher.example/") is None
    assert calls == ["xn--bcher-kva.example"]


@pytest.mark.parametrize("url", [
    "http://localhost/", "http://localhost.localdomain/", "http://localhost4/",
    "http://service.localhost/", "http://ip6-localhost/",
])
def test_rejects_localhost_names_without_dns(url):
    with pytest.raises(UnsafeURL, match="Localhost"):
        check_url(url)


@pytest.mark.parametrize("address", [
    "10.0.0.1", "172.16.0.1", "192.168.1.1", "127.0.0.1", "169.254.1.2",
    "0.0.0.0", "240.0.0.1", "203.0.113.9", "::1", "fc00::1", "fe80::1",
    "::", "2001:db8::1", "::ffff:192.168.1.1",
])
def test_rejects_non_public_ip_literals(address):
    url = f"http://[{address}]/" if ":" in address else f"http://{address}/"
    with pytest.raises(UnsafeURL):
        check_url(url)


def test_accepts_public_ipv6_literal():
    assert check_url("https://[2606:4700:4700::1111]/") is None


@pytest.mark.parametrize("url", [
    "ftp://example.com/", "file:///etc/passwd", "//example.com/", "http:///missing-host",
    "http://example.com:bad/", "http://[not-ip]/", "https://user@example.com/",
])
def test_rejects_invalid_or_unsupported_urls(url):
    with pytest.raises(InvalidURL):
        check_url(url)


@pytest.mark.parametrize("hostname", [
    "bad..example", "-bad.example", "bad-.example", "bad_label.example",
    "a" * 64 + ".example", "999.1.1.1", "127.1", "0x7f000001",
])
def test_rejects_invalid_hostname_labels(hostname):
    with pytest.raises(InvalidURL):
        check_url(f"http://{hostname}/")


@pytest.mark.parametrize("url", [
    "http://%31%32%37.0.0.1/", "http://[fe80::1%25eth0]/",
])
def test_rejects_percent_encoded_or_scoped_hosts(url):
    with pytest.raises(InvalidURL):
        check_url(url)


@pytest.mark.parametrize("url", [
    "http://example.com:0/", "http://example.com:/", "http://example.com:-1/",
    "http://example.com:65536/", "http://example.com:99999/", "http://example.com:abc/",
])
def test_rejects_invalid_and_boundary_ports(url):
    with pytest.raises(InvalidURL):
        check_url(url)


@pytest.mark.parametrize("port", [1, 65535])
def test_accepts_valid_port_boundaries(monkeypatch, port):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: _resolved("93.184.216.34"))
    assert check_url(f"https://example.com:{port}/") is None


def test_rejects_hostname_resolving_to_documentation_range(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: _resolved("203.0.113.9"))
    with pytest.raises(UnsafeURL):
        check_url("https://example.com/")


def test_rejects_mixed_public_and_private_dns_results(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: _resolved("93.184.216.34", "10.0.0.4"),
    )
    with pytest.raises(UnsafeURL):
        check_url("https://example.com/")


@pytest.mark.parametrize("address", [
    "::1", "fc00::1", "fe80::1", "2001:db8::1", "::",
])
def test_rejects_non_public_ipv6_dns_results(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: _resolved(address))
    with pytest.raises(UnsafeURL):
        check_url("https://example.com/")


def test_rejects_ipv4_mapped_public_host_with_private_ipv4(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: _resolved("::ffff:192.168.1.2"))
    with pytest.raises(UnsafeURL):
        check_url("https://example.com/")


def test_dns_failure_fails_closed(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror("name resolution failed")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(DNSResolutionError, match="Could not resolve"):
        check_url("https://example.com/")


def test_empty_dns_result_fails_closed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [])
    with pytest.raises(DNSResolutionError, match="no addresses"):
        check_url("https://example.com/")


@pytest.mark.parametrize("results", [
    42,
    ["not-a-getaddrinfo-result"],
    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ())],
    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("not-an-ip", 0))],
    [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (123, 0))],
])
def test_malformed_dns_results_fail_closed(monkeypatch, results):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: results)
    with pytest.raises(DNSResolutionError, match="malformed data"):
        check_url("https://example.com/")


@pytest.mark.parametrize("url", [
    "http://224.0.0.1/",
    "http://233.252.0.1/",
    "http://239.255.255.250/",
    "http://[ff02::1]/",
    "http://[ff0e::1]/",
    "http://[::ffff:224.0.0.1]/",
])
def test_multicast_literals_are_rejected(url):
    with pytest.raises(UnsafeURL):
        check_url(url)


@pytest.mark.parametrize("address", ["233.252.0.1", "ff0e::1"])
def test_hostname_resolving_to_multicast_is_rejected(monkeypatch, address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [
        (family, socket.SOCK_STREAM, 6, "", (address, 80))])
    with pytest.raises(UnsafeURL):
        check_url("http://multicast.example/")
