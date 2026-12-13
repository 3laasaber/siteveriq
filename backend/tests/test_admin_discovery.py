"""Tests for admin panel discovery in SENSITIVE_PATHS."""

from siteveriq.security_checks import SENSITIVE_PATHS, analyze_exposed_paths


class TestAdminDiscovery:
    def test_admin_paths_in_sensitive_list(self):
        paths = {p for p, _ in SENSITIVE_PATHS}
        assert "admin" in paths
        assert "wp-admin" in paths
        assert "phpmyadmin" in paths
        assert "wp-login.php" in paths
        assert "cpanel" in paths
        assert "manager/html" in paths
        assert "console" in paths

    def test_admin_panel_detected(self):
        accessible = [
            {"path": "admin", "status": 200, "content_type": "text/html"},
            {"path": "wp-admin", "status": 302, "content_type": "text/html"},
        ]
        findings = analyze_exposed_paths(accessible)
        assert len(findings) == 2
        assert all(f["kind"] == "sensitive_path_exposed" for f in findings)
        assert all(f["severity"] == "high" for f in findings)

    def test_admin_404_not_flagged(self):
        accessible = [
            {"path": "admin", "status": 404, "content_type": "text/html"},
        ]
        findings = analyze_exposed_paths(accessible)
        assert len(findings) == 0

    def test_non_admin_path_not_flagged(self):
        accessible = [
            {"path": "about", "status": 200, "content_type": "text/html"},
        ]
        findings = analyze_exposed_paths(accessible)
        assert len(findings) == 0
