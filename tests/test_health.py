"""Tests for the health check endpoint."""

from unittest.mock import patch


class TestHealthCheck:
    def test_health_ok(self, client, mock_db):
        """Health endpoint returns 200 when DB is reachable."""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200
        assert data["data"]["status"] == "healthy"
        assert data["data"]["database"] == "正常"

    def test_health_db_error(self, client, mock_db):
        """Health endpoint returns 200 even when DB fails (graceful degradation)."""
        with patch("main.get_db_connection", side_effect=Exception("connection refused")):
            resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "database" in data["data"]
