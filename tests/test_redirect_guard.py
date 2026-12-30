"""A public address that redirects to loopback, an RFC1918 host or a cloud metadata address must
be refused before a connection is made - on every hop, and in the optional Scrapling retry too.

Reported 2026-12-22 by mark@mergestorm.ai: read_source validated the address it was handed and
then let httpx follow whatever redirect came back, so a public link that answered 302 to
127.0.0.1 was read anyway. The check now runs inside the transport, which httpx asks once per
hop, so the caller cannot forget it, and hard_page() walks its own redirect chain and checks
each Location before handing the next URL to Scrapling.

The local servers below stand in for public hosts, which is the one thing a hermetic test cannot
provide; that is why the guarded client is built with allow_hosts. Only the stand-in ports are
exempt, so every redirect target here is still refused for being loopback, private or link-local.
"""
import http.server
import sys
import threading
import types

import httpx
import pytest

from sourcerouter import fetch, netguard
from sourcerouter import http as srhttp


# ---------- a local server that records what reached it ----------

class _Server:
    def __init__(self, responder):
        self.hits = []
        hits, answer = self.hits, responder

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                status, headers, body = answer(self.path)
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.host_port = f"127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def serve():
    made = []

    def make(responder):
        s = _Server(responder)
        made.append(s)
        return s

    yield make
    for s in made:
        s.close()


def ok(body: bytes, ctype="text/plain"):
    return lambda path: (200, {"Content-Type": ctype}, body)


def redirect_to(target: str):
    return lambda path: (302, {"Location": target}, b"")


def _use(monkeypatch, *stand_ins):
    """Point read_source at a guarded client that exempts the stand-in servers only."""
    allow = {s.host_port for s in stand_ins}

    def make(*a, **k):
        return srhttp.client(allow_hosts=allow, **k)

    monkeypatch.setattr(fetch, "client", make)
    # the address handed in is the public one; the guard on each hop is what these tests test
    monkeypatch.setattr(fetch, "_check", lambda u: None)


# ---------- the two regression tests the reviewers asked for ----------

def test_a_normal_public_request_still_works(monkeypatch, serve):
    page = serve(ok(b"a public page with real content in it"))
    _use(monkeypatch, page)
    out = fetch.read_source(page.url + "/article")
    assert out["ok"] is True and out["kind"] == "page"
    assert "real content" in out["content"] and out["fetcher"] == "plain"
    assert page.hits == ["/article"]


def test_a_redirect_to_another_public_address_is_still_followed(monkeypatch, serve):
    second = serve(ok(b"the second public page"))
    first = serve(redirect_to(second.url + "/moved"))
    _use(monkeypatch, first, second)
    out = fetch.read_source(first.url + "/start")
    assert out["ok"] is True and "second public page" in out["content"]
    assert first.hits == ["/start"] and second.hits == ["/moved"]


def test_a_redirect_to_loopback_is_refused_before_connecting(monkeypatch, serve):
    secret = serve(ok(b"INTERNAL-ONLY: db password"))
    start = serve(redirect_to(secret.url + "/secret"))
    _use(monkeypatch, start)
    out = fetch.read_source(start.url + "/page")
    assert out["ok"] is False and "refused" in out["error"]
    assert start.hits == ["/page"], "the allowed first hop should have been fetched"
    assert secret.hits == [], "the redirect target was connected to"


@pytest.mark.parametrize("target", [
    "http://10.20.30.40/admin",                              # RFC1918
    "http://192.168.1.1/router",                             # RFC1918
    "http://172.16.5.5/internal",                            # RFC1918
    "http://169.254.169.254/latest/meta-data/iam/security-credentials/",  # cloud metadata
    "http://[::1]:8080/local",                               # IPv6 loopback
    "http://127.0.0.1:6379/",                                # loopback
])
def test_a_redirect_to_a_private_or_metadata_address_is_refused(monkeypatch, serve, target):
    start = serve(redirect_to(target))
    _use(monkeypatch, start)
    out = fetch.read_source(start.url + "/page")
    assert out["ok"] is False and "refused" in out["error"]
    assert start.hits == ["/page"]


def test_every_hop_is_checked_not_only_the_first(monkeypatch, serve):
    second = serve(redirect_to("http://10.9.9.9/final"))
    first = serve(redirect_to(second.url + "/step2"))
    _use(monkeypatch, first, second)
    out = fetch.read_source(first.url + "/step1")
    assert out["ok"] is False and "refused" in out["error"]
    assert first.hits == ["/step1"] and second.hits == ["/step2"]


# ---------- the address check itself ----------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1/",
    "http://2130706433/",            # decimal spelling of 127.0.0.1
    "http://0177.0.0.1/",            # octal spelling of 127.0.0.1
    "http://0.0.0.0/",
    "http://[::1]/",
    "http://[::ffff:127.0.0.1]/",    # IPv4-mapped loopback
    "http://10.0.0.1/",
    "http://100.64.0.1/",            # carrier NAT, where a lot of internal services sit
    "http://169.254.169.254/",
    "ftp://example.com/",
    "file:///etc/passwd",
])
def test_a_private_or_local_address_is_refused_directly(url):
    with pytest.raises(netguard.Refused):
        netguard.check_url(url)


@pytest.mark.parametrize("url", [
    "http://93.184.216.34/",
    "https://93.184.216.34/page",
    "http://[2606:4700:4700::1111]/",
])
def test_a_public_address_is_allowed(url):
    netguard.check_url(url)


def test_the_peer_address_is_checked_after_connecting():
    """A name can resolve public for the check and private for the connection (DNS rebinding)."""
    class Stream:
        def __init__(self, addr):
            self.addr = addr

        def get_extra_info(self, name):
            return self.addr if name == "server_addr" else None

    request = httpx.Request("GET", "http://example.com/page")

    def response(addr):
        return types.SimpleNamespace(extensions={"network_stream": Stream(addr)},
                                     close=lambda: None)

    with pytest.raises(netguard.Refused):
        netguard.check_peer(request, response(("127.0.0.1", 80)))
    with pytest.raises(netguard.Refused):
        netguard.check_peer(request, response(("169.254.169.254", 80)))
    netguard.check_peer(request, response(("93.184.216.34", 80)))  # public peer is fine
    netguard.check_peer(request, types.SimpleNamespace(extensions={}))  # no stream to inspect


def test_the_peer_check_stands_down_when_a_proxy_is_configured(monkeypatch):
    """Behind a proxy the peer is the proxy, so the peer check would refuse every request. The
    per-hop address check still runs; only this second check stands down."""
    class Stream:
        def get_extra_info(self, name):
            return ("10.0.0.5", 3128) if name == "server_addr" else None

    response = types.SimpleNamespace(extensions={"network_stream": Stream()}, close=lambda: None)
    request = httpx.Request("GET", "http://example.com/page")
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.setenv("https_proxy", "http://10.0.0.5:3128")
    netguard.check_peer(request, response)  # does not raise
    monkeypatch.delenv("https_proxy")
    with pytest.raises(netguard.Refused):
        netguard.check_peer(request, response)


# ---------- the optional Scrapling retry path ----------

def _fake_scrapling(monkeypatch, responses):
    """A stand-in for scrapling.fetchers.Fetcher that records every call."""
    calls = []

    class Fetcher:
        @staticmethod
        def get(url, timeout=30, follow_redirects=True):
            calls.append({"url": url, "follow_redirects": follow_redirects})
            status, headers, body = responses[min(len(calls) - 1, len(responses) - 1)]
            return types.SimpleNamespace(status=status, headers=headers, body=body, url=url)

    mod = types.ModuleType("scrapling.fetchers")
    mod.Fetcher = Fetcher
    pkg = types.ModuleType("scrapling")
    pkg.fetchers = mod
    monkeypatch.setitem(sys.modules, "scrapling", pkg)
    monkeypatch.setitem(sys.modules, "scrapling.fetchers", mod)
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")
    monkeypatch.setattr(fetch, "scrapling_available", lambda: True)
    return calls


def test_scrapling_retry_never_asks_for_a_private_address(monkeypatch):
    calls = _fake_scrapling(monkeypatch, [(200, {}, b"<p>metadata</p>")])
    out = fetch.hard_page("http://169.254.169.254/latest/meta-data/iam/security-credentials/")
    assert "refused" in out["error"] and "html" not in out
    assert calls == [], "scrapling was handed a private address"


def test_scrapling_retry_refuses_a_redirect_to_a_private_address(monkeypatch):
    calls = _fake_scrapling(monkeypatch, [(302, {"location": "http://127.0.0.1:6379/x"}, b""),
                                          (200, {}, b"<p>internal</p>")])
    out = fetch.hard_page("https://93.184.216.34/hard")
    assert "refused" in out["error"] and "html" not in out
    assert len(calls) == 1, "the private hop was requested"
    assert calls[0]["follow_redirects"] is False, "scrapling must not follow redirects by itself"


def test_scrapling_retry_still_follows_a_redirect_to_a_public_address(monkeypatch):
    calls = _fake_scrapling(monkeypatch, [(302, {"location": "https://93.184.216.34/final"}, b""),
                                          (200, {}, b"<html><body><p>hard page</p></body></html>")])
    out = fetch.hard_page("https://93.184.216.34/hard")
    assert out["status"] == 200 and "hard page" in out["html"]
    assert [c["url"] for c in calls] == ["https://93.184.216.34/hard",
                                         "https://93.184.216.34/final"]
    assert all(c["follow_redirects"] is False for c in calls)


def test_scrapling_retry_refuses_when_it_cannot_turn_redirects_off(monkeypatch):
    """An older scrapling has no follow_redirects: refuse the retry rather than let it follow blind."""
    mod = types.ModuleType("scrapling.fetchers")

    class Fetcher:
        @staticmethod
        def get(url, timeout=30):
            raise AssertionError("must not be called without redirect control")

    mod.Fetcher = Fetcher
    pkg = types.ModuleType("scrapling")
    pkg.fetchers = mod
    monkeypatch.setitem(sys.modules, "scrapling", pkg)
    monkeypatch.setitem(sys.modules, "scrapling.fetchers", mod)
    monkeypatch.setenv("SOURCEROUTER_SCRAPLING", "1")
    monkeypatch.setattr(fetch, "scrapling_available", lambda: True)
    out = fetch.hard_page("https://93.184.216.34/hard")
    assert "too old" in out["error"] and "html" not in out


def test_read_source_does_not_fall_back_to_scrapling_for_a_private_redirect(monkeypatch):
    calls = _fake_scrapling(monkeypatch, [(302, {"location": "http://10.0.0.5/x"}, b""),
                                          (200, {}, b"<p>internal</p>")])

    class Boom:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, *a, **k):
            raise RuntimeError("403 blocked")

    monkeypatch.setattr(fetch, "_check", lambda u: None)
    monkeypatch.setattr(fetch, "client", lambda *a, **k: Boom())
    out = fetch.read_source("https://93.184.216.34/hard")
    assert out["ok"] is False and "refused" in out["error"]
    assert "internal" not in (out.get("content") or "")
    assert [c["url"] for c in calls] == ["https://93.184.216.34/hard"], \
        "the fallback followed the redirect to a private address"
