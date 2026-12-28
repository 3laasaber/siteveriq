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

    def test_admin_page_is_a_note_and_not_an_exposed_file(self):
        accessible = [
            {"path": "admin", "status": 200, "content_type": "text/html"},
            {"path": "wp-admin", "status": 200, "content_type": "text/html"},
        ]
        (f,) = analyze_exposed_paths(accessible)
        assert f["kind"] == "admin_page_reachable" and f["severity"] == "info"
        assert f["evidence"]["paths"] == "/admin, /wp-admin"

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
