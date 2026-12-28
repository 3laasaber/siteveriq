"""Tests for the dependency vulnerability tracker."""

import http.server
import json
import threading

import pytest

from siteveriq import vuln_tracker
from siteveriq.security_checks import analyze_security_headers
from siteveriq.vuln_tracker import KNOWN_PACKAGES, check_dependencies, extract_technologies


class TestExtractTechnologies:
    def test_server_header_apache(self):
        findings = [
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51 (Ubuntu)"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1
        assert techs[0]["name"] == "apache"
        assert techs[0]["version"] == "2.4.51"
        assert techs[0]["ecosystem"] == "Bitnami"

    def test_server_header_nginx(self):
        findings = [
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "nginx/1.18.0"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1
        assert techs[0]["name"] == "nginx"
        assert techs[0]["version"] == "1.18.0"

    def test_powered_by_php(self):
        findings = [
            {"kind": "powered_by_disclosure", "evidence": {"header": "x-powered-by", "value": "PHP/8.1.2"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1
        assert techs[0]["name"] == "php"
        assert techs[0]["version"] == "8.1.2"
        assert techs[0]["ecosystem"] == "Bitnami"

    def test_powered_by_express(self):
        findings = [
            {"kind": "powered_by_disclosure", "evidence": {"header": "x-powered-by", "value": "Express"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 0  # no version number

    def test_no_version(self):
        findings = [
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "nginx"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 0

    def test_multiple_technologies(self):
        findings = [
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
            {"kind": "powered_by_disclosure", "evidence": {"header": "x-powered-by", "value": "PHP/8.1.2"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 2

    def test_deduplication(self):
        findings = [
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
            {"kind": "server_version_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1

    def test_no_findings(self):
        techs = extract_technologies([])
        assert techs == []

    def test_unrelated_findings(self):
        findings = [
            {"kind": "missing_hsts", "evidence": {"header": "strict-transport-security"}},
        ]
        techs = extract_technologies(findings)
        assert techs == []

    def test_evidence_as_json_string(self):
        import json
        findings = [
            {"kind": "server_version_disclosure", "evidence": json.dumps({"header": "server", "value": "nginx/1.20.1"})},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1
        assert techs[0]["version"] == "1.20.1"


class TestCheckDependencies:
    def test_no_techs(self):
        result = check_dependencies([])
        assert result["technologies"] == []
        assert result["vulnerabilities"] == []
        assert result["total_vulns"] == 0

    def test_structure(self):
        result = check_dependencies([{"kind": "other", "evidence": {}}])
        assert "technologies" in result
        assert "vulnerabilities" in result
        assert "total_vulns" in result
        assert "high_count" in result
        assert "medium_count" in result
        assert "low_count" in result


def lookups(**headers):
    found = analyze_security_headers({k.replace("_", "-"): v for k, v in headers.items()}, "https://shop.example/")
    return [(t["ecosystem"], t["name"], t["version"]) for t in extract_technologies(found)]


class TestFromHeadersToLookup:
    def test_both_headers_reach_the_lookup(self):
        assert lookups(server="nginx/1.18.0", x_powered_by="PHP/8.1.2") == \
            [("Bitnami", "nginx", "1.18.0"), ("Bitnami", "php", "8.1.2")]

    def test_every_product_gets_its_own_version(self):
        assert lookups(server="Apache/2.4.51 (Ubuntu) mod_ssl/2.4.51 PHP/7.4.3-4ubuntu2.18") == \
            [("Bitnami", "apache", "2.4.51"), ("Bitnami", "php", "7.4.3")]
        assert lookups(server="Jetty(9.4.31.v20200723)") == \
            [("Maven", "org.eclipse.jetty:jetty-server", "9.4.31.v20200723")]

    def test_other_products_are_not_taken_for_a_known_one(self):
        # Tomcat's connector is not Apache httpd 1.1, and .NET Framework is not ASP.NET Core.
        assert lookups(server="Apache-Coyote/1.1", x_powered_by="ASP.NET 4.0.30319") == []


# Ecosystem names of the OSV schema ("Defined ecosystems", read 28 December 2026). OSV.dev matches them exactly.
OSV_ECOSYSTEMS = {"Bitnami", "Maven", "npm", "Packagist", "PyPI", "RubyGems"}


def test_only_documented_ecosystems_are_queried():
    assert {ecosystem for ecosystem, _ in KNOWN_PACKAGES.values()} <= OSV_ECOSYSTEMS


@pytest.fixture
def osv(monkeypatch):
    """A local stand-in for OSV.dev: {package: list of answers, or an HTTP error status}."""
    answers, seen = {}, []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(query)
            answer = answers.get(query["package"]["name"], {})
            if isinstance(answer, list):
                answer = answer[int(query.get("page_token", 0))]
            body = json.dumps(answer).encode() if isinstance(answer, dict) else b"no"
            self.send_response(200 if isinstance(answer, dict) else answer)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(vuln_tracker, "OSV_API", f"http://127.0.0.1:{srv.server_address[1]}/v1/query")
    yield answers, seen
    srv.shutdown()


def techs(server, powered_by):
    return analyze_security_headers({"Server": server, "X-Powered-By": powered_by}, "https://shop.example/")


# Shape and values as published in github.com/bitnami/vulndb.
BIT = {"id": "BIT-nginx-2021-23017", "details": "1-byte memory overwrite", "aliases": ["CVE-2021-23017"],
       "affected": [{"severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:L"}]}],
       "database_specific": {"severity": "High"}}


def test_a_failed_lookup_is_reported_as_failed(osv):
    answers, seen = osv
    answers.update({"nginx": {"vulns": [BIT]}, "php": 503})
    out = check_dependencies(techs("nginx/1.18.0", "PHP/8.1.2"))
    assert [(t["name"], t["status"]) for t in out["technologies"]] == [("nginx", "checked"), ("php", "failed")]
    assert out["failed_count"] == 1 and out["total_vulns"] == out["high_count"] == 1
    (vuln,) = out["vulnerabilities"][0]["vulnerabilities"]
    assert (vuln["cve"], vuln["severity"], vuln["summary"]) == ("CVE-2021-23017", "high", "1-byte memory overwrite")
    assert seen[0] == {"version": "1.18.0", "package": {"name": "nginx", "ecosystem": "Bitnami"}}


def test_no_answer_and_nonsense_are_failures_and_an_empty_answer_is_not(osv, monkeypatch):
    answers, _ = osv
    answers.update({"nginx": [], "php": {}})
    out = check_dependencies(techs("nginx/1.18.0", "PHP/8.1.2"))  # nginx: the connection breaks off
    assert [t["status"] for t in out["technologies"]] == ["failed", "checked"]
    monkeypatch.setattr(vuln_tracker, "OSV_API", "http://127.0.0.1:9/")
    out = check_dependencies(techs("nginx/1.18.0", "PHP/8.1.2"))
    assert out["failed_count"] == 2 and out["total_vulns"] == 0


def test_all_pages_of_an_answer_are_read(osv):
    answers, _ = osv
    answers["nginx"] = [{"vulns": [BIT], "next_page_token": "1"}, {"vulns": [BIT | {"id": "BIT-2"}]}]
    assert check_dependencies(techs("nginx/1.18.0", ""))["total_vulns"] == 2


def test_the_api_shows_the_failure(settings, osv):
    from .test_product_api import create_app, make_run, tenant_client

    answers, _ = osv
    answers["nginx"] = 500
    app = create_app(settings)
    c = tenant_client(app, "v@example.com")
    r = c.get(f"/api/runs/{make_run(app, c, techs('nginx/1.18.0', ''))}/vulnerabilities")
    assert r.status_code == 200 and r.json()["failed_count"] == 1
    assert r.json()["technologies"][0]["status"] == "failed"
