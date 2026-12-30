"""One place that decides whether a URL may be fetched, checked again on every redirect hop.

read_source used to validate the address it was handed and then let httpx follow whatever
redirect came back, so a public link that answered 302 to 127.0.0.1, an RFC1918 host or a
cloud metadata address was read anyway (reported 2026-12-22 by mark@mergestorm.ai). The check
now lives in one pair of hooks on the shared client, so it runs on the first hop and on every
hop after it, immediately before a connection is asked for, and every caller of .http.client
inherits it without having to remember.

Two checks, because they answer different questions:
  * before connecting - what does this hostname resolve to right now? A name that answers with
    any private, loopback, link-local, reserved or carrier-NAT address is refused, even if it
    also answers with a public one, so a split-horizon or round-robin name cannot be used to
    slip a second answer past the check.
  * after connecting - which address did the socket actually reach? A name can resolve public
    for the check and private for the connection (DNS rebinding), so the peer address is
    compared too and a response from a private peer is dropped.

The check rides on httpx's request and response event hooks rather than on a wrapped transport:
httpx fires the request hook once per hop, inside its redirect loop and before the transport is
asked for a connection, and a wrapped transport would switch off httpx's own environment-proxy
handling (it only reads HTTP(S)_PROXY when it builds the transport itself).

hard_page() (the optional Scrapling retry) cannot use the hooks, so it turns Scrapling's own
redirect following off and walks the chain itself, checking each Location before the next
request. Scrapling >= 0.5 also has a "safe" redirect mode of its own; this does not rely on it.

hooks(allow_hosts=...) is the test seam: an exact host:port listed there is exempt, so a test can
stand a local server in for a public one. Nothing in the package passes it.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from urllib.parse import urlparse

# Carrier-grade NAT (RFC 6598) is not reachable from the public internet and is where a lot of
# internal services sit. Python does not classify it as private, so it is named here.
_EXTRA_BLOCKED = (ipaddress.ip_network("100.64.0.0/10"),)


class Refused(Exception):
    """The URL may not be fetched. Raised before a connection is opened."""


def _as_ip(value: str):
    try:
        return ipaddress.ip_address(str(value).split("%")[0])  # drop an IPv6 zone id
    except ValueError:
        raise Refused(f"not an IP address: {value}")


def is_blocked(ip) -> bool:
    """True for an address no public request should ever reach."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # ::ffff:127.0.0.1 is loopback
    if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
            or ip.is_multicast or ip.is_unspecified):
        return True
    return any(ip in net for net in _EXTRA_BLOCKED if net.version == ip.version)


def resolve(host: str, port=None) -> list:
    """Every address this hostname currently answers with. Fails closed."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise Refused(f"host does not resolve: {host}")
    addrs = []
    for info in infos:
        try:
            addrs.append(_as_ip(info[4][0]))
        except Refused:
            continue
    if not addrs:
        raise Refused(f"host does not resolve: {host}")
    return addrs


def _host_port(url: str):
    u = urlparse(url)
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        raise Refused(f"bad port in {url}")
    return (u.hostname or "").lower(), port


def check_url(url: str, allow_hosts=frozenset()) -> None:
    """Refuse anything that is not http(s) to a host whose every address is public."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Refused("only http(s) URLs")
    host, port = _host_port(url)
    if f"{host}:{port}" in allow_hosts:
        return
    for ip in resolve(host, port):
        if is_blocked(ip):
            raise Refused(f"{host} resolves to a private or local address ({ip})")


_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
               "http_proxy", "https_proxy", "all_proxy")


def _through_a_proxy() -> bool:
    """With a proxy configured the peer is the proxy, not the site, so the peer check says nothing."""
    return any(os.environ.get(k) for k in _PROXY_VARS)


def check_peer(request, response, allow_hosts=frozenset()) -> None:
    """Refuse a response that came back from a private address, whatever the name resolved to."""
    if _through_a_proxy():
        return
    stream = (getattr(response, "extensions", None) or {}).get("network_stream")
    if stream is None:
        return
    try:
        addr = stream.get_extra_info("server_addr")
    except Exception:
        return
    if not addr:
        return
    host, port = _host_port(str(request.url))
    if f"{host}:{port}" in allow_hosts:
        return
    ip = _as_ip(addr[0])
    if is_blocked(ip):
        response.close()
        raise Refused(f"connected to a private or local address ({ip})")


def hooks(allow_hosts=()) -> dict:
    """httpx event hooks that check every hop. Pass as event_hooks= to httpx.Client."""
    allow = frozenset(allow_hosts)

    def before(request):
        check_url(str(request.url), allow)

    def after(response):
        check_peer(response.request, response, allow)

    return {"request": [before], "response": [after]}
