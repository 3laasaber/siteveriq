"""Tests for the dependency vulnerability tracker."""

from siteveriq.vuln_tracker import extract_technologies, check_dependencies


class TestExtractTechnologies:
    def test_server_header_apache(self):
        findings = [
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51 (Ubuntu)"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 1
        assert techs[0]["name"] == "httpd"
        assert techs[0]["version"] == "2.4.51"
        assert techs[0]["ecosystem"] == "Apache"

    def test_server_header_nginx(self):
        findings = [
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "nginx/1.18.0"}},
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
        assert techs[0]["ecosystem"] == "Packagist"

    def test_powered_by_express(self):
        findings = [
            {"kind": "powered_by_disclosure", "evidence": {"header": "x-powered-by", "value": "Express"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 0  # no version number

    def test_no_version(self):
        findings = [
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "nginx"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 0

    def test_multiple_technologies(self):
        findings = [
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
            {"kind": "powered_by_disclosure", "evidence": {"header": "x-powered-by", "value": "PHP/8.1.2"}},
        ]
        techs = extract_technologies(findings)
        assert len(techs) == 2

    def test_deduplication(self):
        findings = [
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
            {"kind": "server_disclosure", "evidence": {"header": "server", "value": "Apache/2.4.51"}},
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
            {"kind": "server_disclosure", "evidence": json.dumps({"header": "server", "value": "nginx/1.20.1"})},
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
