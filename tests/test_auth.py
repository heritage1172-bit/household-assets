"""Tests for authentication endpoints."""

from datetime import timedelta
from unittest.mock import patch

import pytest

from auth.jwt import create_access_token, verify_password


class TestLogin:
    def test_login_success(self, client, mock_db):
        """Valid credentials return 200 with token."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {"账号": "damo", "密码": hashed_pw}
        with patch("auth.jwt.pwd_context.verify", return_value=True):
            resp = client.post("/api/login", json={"username": "damo", "password": "anypassword"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200
        assert "token" in data["data"]
        assert data["data"]["username"] == "damo"

    def test_login_failure_wrong_password(self, client, mock_db):
        """Invalid credentials return 401."""
        mock_db.fetchone.return_value = {"账号": "damo", "密码": "$2b$12$wronghash"}
        with patch("auth.jwt.pwd_context.verify", return_value=False):
            resp = client.post("/api/login", json={"username": "damo", "password": "wrongpassword"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False

    def test_login_failure_user_not_found(self, client, mock_db):
        """Nonexistent user returns 401."""
        mock_db.fetchone.return_value = None
        resp = client.post("/api/login", json={"username": "nobody", "password": "testpassword123"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestJWT:
    def test_jwt_expired_token(self, client, mock_db):
        """Expired token returns 401 on protected endpoint."""
        expired_token = create_access_token(subject="damo", expires_delta=timedelta(seconds=-1))
        resp = client.get("/api/me", headers={"Authorization": f"Bearer {expired_token}"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False

    def test_jwt_invalid_token(self, client):
        """Malformed token returns 401."""
        resp = client.get("/api/me", headers={"Authorization": "Bearer invalidtoken"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestMe:
    def test_get_current_user_info(self, client, auth_headers_admin):
        """Authenticated request to /api/me returns user info."""
        resp = client.get("/api/me", headers=auth_headers_admin)
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "damo"
        assert data["data"]["role"] == "all"

    def test_me_no_token(self, client):
        """Request without token returns 401."""
        resp = client.get("/api/me")
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestRegister:
    def test_register_admin_only(self, client, auth_headers_admin, mock_db):
        """Admin can register new user."""
        mock_db.fetchone.side_effect = [None, None]  # user not exists, insert ok
        resp = client.post("/api/register", json={"username": "newuser", "password": "newpassword123"}, headers=auth_headers_admin)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_register_non_admin_forbidden(self, client, auth_headers_restricted):
        """Non-admin cannot register users (403)."""
        resp = client.post("/api/register", json={"username": "newuser", "password": "newpassword123"}, headers=auth_headers_restricted)
        assert resp.status_code == 403
        assert resp.json()["success"] is False


class TestChangePassword:
    def test_change_password_success(self, client, auth_headers_admin, mock_db):
        """Valid old password allows change."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly123456789012345678901"
        mock_db.fetchone.return_value = {"账号": "damo", "密码": hashed_pw}
        with patch("auth.jwt.pwd_context.verify", return_value=True):
            resp = client.post("/api/change-password", json={"old_password": "oldpass123", "new_password": "newpass12345"}, headers=auth_headers_admin)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_change_password_wrong_old(self, client, auth_headers_admin, mock_db):
        """Wrong old password returns 400."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly123456789012345678901"
        mock_db.fetchone.return_value = {"账号": "damo", "密码": hashed_pw}
        with patch("auth.jwt.pwd_context.verify", return_value=False):
            resp = client.post("/api/change-password", json={"old_password": "wrongold", "new_password": "newpass12345"}, headers=auth_headers_admin)
        assert resp.status_code == 400
        assert resp.json()["success"] is False
