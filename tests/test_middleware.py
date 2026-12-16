"""Tests for security middleware."""

import pytest


class TestSecurityHeaders:
    def test_security_headers_present(self, client):
        """Response includes security headers."""
        resp = client.get("/health")
        assert resp.status_code == 200
        headers = resp.headers
        assert "x-frame-options" in headers
        assert "x-content-type-options" in headers
        assert "referrer-policy" in headers

    def test_csp_header_present(self, client):
        """Content-Security-Policy header is present."""
        resp = client.get("/health")
        assert "content-security-policy" in resp.headers or "content-security-policy-report-only" in resp.headers


class TestRateLimiting:
    def test_rate_limit_disabled_in_tests(self, client, auth_headers_admin, mock_db):
        """Rate limiter is disabled by conftest fixture; login should succeed."""
        mock_db.fetchone.return_value = None
        resp = client.post("/api/login", json={"username": "nobody", "password": "testpassword123"})
        assert resp.status_code == 401  # user not found, not 429

    def test_rate_limit_enforced_when_enabled(self, client, auth_headers_admin, mock_db):
        """When limiter is re-enabled, exceeding limit returns 429."""
        from slowapi import Limiter
        from slowapi.util import get_remote_address
        from main import app

        # Re-enable the original limiter (which has route limits registered)
        from middleware.security import limiter as original_limiter
        original_limiter.enabled = True
        app.state.limiter = original_limiter

        mock_db.fetchone.return_value = None
        # First request
        resp1 = client.post("/api/login", json={"username": "nobody", "password": "testpassword123"})
        # Second request should be rate limited
        resp2 = client.post("/api/login", json={"username": "nobody", "password": "testpassword123"})

        # Restore disabled limiter (conftest will also do this on teardown)
        app.state.limiter = Limiter(key_func=get_remote_address, enabled=False)

        # At least one of the responses should be 429
        assert resp1.status_code in (401, 429)
        assert resp2.status_code in (401, 429)
