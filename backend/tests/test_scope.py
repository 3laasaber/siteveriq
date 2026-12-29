from dataclasses import replace

import pytest

from siteveriq.scope import ScopeError, looks_destructive, same_origin, validate_target


def fake_resolver(mapping):
    def resolve(host, port):
        if host not in mapping:
            raise ScopeError(f"Host '{host}' does not resolve.")
        return tuple(mapping[host])

    return resolve


PUBLIC = fake_resolver({"shop.example.com": ["93.184.215.14"]})


@pytest.mark.parametrize("url", [
    "ftp://shop.example.com/",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "http://user:pw@shop.example.com/",
    "http://shop.example.com:8080/",
    "",
    "http:///nohost",
])
def test_rejects_bad_urls(settings, url):
    with pytest.raises(ScopeError):
        validate_target(url, settings, resolver=PUBLIC)


@pytest.mark.parametrize("addr", [
    "127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1", "169.254.169.254", "100.64.0.1",
    "0.0.0.0", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1", "224.0.0.1", "240.0.0.1",
])
def test_rejects_non_public_resolution(settings, addr):
    resolver = fake_resolver({"evil.example.com": [addr]})
    with pytest.raises(ScopeError):
        validate_target("https://evil.example.com/", settings, resolver=resolver)


def test_rejects_if_any_address_is_private(settings):
    resolver = fake_resolver({"mixed.example.com": ["93.184.215.14", "10.0.0.1"]})
    with pytest.raises(ScopeError):
        validate_target("https://mixed.example.com/", settings, resolver=resolver)


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://[::1]/", "http://localhost/", "http://metadata.internal/"])
def test_rejects_literal_local_targets(settings, url):
    with pytest.raises(ScopeError):
        validate_target(url, settings, resolver=fake_resolver({"localhost": ["127.0.0.1"], "metadata.internal": ["10.1.1.1"]}))


def test_accepts_public_and_pins_dns(settings):
    t = validate_target("https://Shop.Example.com/path?q=1#frag", settings, resolver=PUBLIC)
    assert t.origin == "https://shop.example.com"
    assert t.url == "https://shop.example.com/path?q=1"
    assert t.host_resolver_rules() == "MAP shop.example.com 93.184.215.14, MAP * ~NOTFOUND"


def test_allowlisted_local_fixture_only_exact_hostport(settings):
    s = replace(settings, allowed_private_targets=["127.0.0.1:8100"])
    t = validate_target("http://127.0.0.1:8100/", s)
    assert t.private_allowed and t.host_resolver_rules() == "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"
    with pytest.raises(ScopeError):
        validate_target("http://127.0.0.1:8101/", s)


def test_same_origin():
    from siteveriq.scope import Target

    t = Target("http://a.test/", "http", "a.test", 80, ("93.184.215.14",), False)
    assert same_origin("http://a.test/x", t)
    assert same_origin("http://A.test:80/x", t)
    assert not same_origin("https://a.test/x", t)
    assert not same_origin("http://a.test:8080/x", t)
    assert not same_origin("http://b.a.test/x", t)


def test_destructive_hints():
    assert looks_destructive("/admin/delete-all", "")
    assert looks_destructive("", "Log out")
    assert looks_destructive("", "حذف الحساب")
    assert not looks_destructive("/products", "Dropdown menu")


def test_the_ipv4_address_is_used_first(monkeypatch):
    import socket

    from siteveriq import scope
    found = [(socket.AF_INET6, 1, 6, "", ("2606:4700::1", 443, 0, 0)), (socket.AF_INET, 1, 6, "", ("93.184.216.34", 443)),
             (socket.AF_INET, 1, 6, "", ("93.184.216.35", 443))]
    monkeypatch.setattr(scope.socket, "getaddrinfo", lambda *a, **k: found)
    assert scope.resolve("shop.example", 443) == ("93.184.216.34", "93.184.216.35", "2606:4700::1")
    monkeypatch.setattr(scope.socket, "getaddrinfo", lambda *a, **k: found[:1])
    assert scope.resolve("shop.example", 443) == ("2606:4700::1",)  # a site with IPv6 only
