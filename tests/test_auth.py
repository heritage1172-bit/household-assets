"""Tests for authentication endpoints."""

from datetime import timedelta
from unittest.mock import patch

from auth.jwt import create_access_token


class TestLogin:
    def test_login_success(self, client, mock_db):
        """Valid credentials return 200 with token."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {"用户": "damo", "密码": hashed_pw, "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "damo", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200
        assert "token" in data["data"]
        assert data["data"]["username"] == "damo"
        assert data["data"]["role"] == "admin"
        assert data["data"]["permissions"] == []

    def test_login_member_role_maps_to_user(self, client, mock_db):
        """Non-admin database roles are exposed as external role 'user'."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {"用户": "member_user", "密码": hashed_pw, "角色": "member"}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "member_user", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "member_user"
        assert data["data"]["role"] == "user"
        assert data["data"]["permissions"] == []

    def test_login_queries_users_table(self, client, mock_db):
        """Login should read credentials from the users table."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {"用户": "damo", "密码": hashed_pw, "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "damo", "password": "anypassword"})

        assert resp.status_code == 200
        query_args = mock_db.execute.call_args_list[0][0]
        assert query_args[0] == "SELECT 用户, 密码, 角色 FROM users WHERE 用户 = %s LIMIT 1"
        assert query_args[1] == ("damo",)

    def test_login_failure_wrong_password(self, client, mock_db):
        """Invalid credentials return 401."""
        mock_db.fetchone.return_value = {"用户": "damo", "密码": "$2b$12$wronghash", "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=False):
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
    def test_jwt_expired_token(self, client):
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
    def test_get_current_user_info(self, client, auth_headers_admin, mock_db):
        """Authenticated request to /api/me returns user info."""
        mock_db.fetchone.return_value = {"用户": "damo", "角色": "admin"}

        resp = client.get("/api/me", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "damo"
        assert data["data"]["role"] == "admin"
        assert data["data"]["permissions"] == []

    def test_get_current_user_info_member_role_maps_to_user(self, client, auth_headers_member, mock_db):
        """Non-admin database roles are exposed as external role 'user'."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}

        resp = client.get("/api/me", headers=auth_headers_member)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "member_user"
        assert data["data"]["role"] == "user"
        assert data["data"]["permissions"] == []

    def test_me_no_token(self, client):
        """Request without token returns 401."""
        resp = client.get("/api/me")
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestRegister:
    def test_register_admin_only(self, client, auth_headers_admin, mock_db):
        """Admin can register new user."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            None,
        ]

        resp = client.post(
            "/api/register",
            json={"username": "newuser", "password": "newpassword123"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        assert resp.json()["success"] is True
        query_args = mock_db.execute.call_args_list[-1][0]
        assert query_args[0] == "INSERT INTO users (用户, 密码, 角色) VALUES (%s, %s, %s)"
        assert query_args[1][0] == "newuser"
        assert query_args[1][2] == "member"

    def test_register_non_admin_forbidden(self, client, auth_headers_member, mock_db):
        """Non-admin cannot register users (403)."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}

        resp = client.post(
            "/api/register",
            json={"username": "newuser", "password": "newpassword123"},
            headers=auth_headers_member,
        )

        assert resp.status_code == 403
        assert resp.json()["success"] is False


class TestChangePassword:
    def test_change_password_success(self, client, auth_headers_admin, mock_db):
        """Valid old password allows change."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly123456789012345678901"
        mock_db.fetchone.return_value = {"用户": "damo", "密码": hashed_pw, "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post(
                "/api/change-password",
                json={"old_password": "oldpass123", "new_password": "newpass12345"},
                headers=auth_headers_admin,
            )

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_change_password_wrong_old(self, client, auth_headers_admin, mock_db):
        """Wrong old password returns 400."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly123456789012345678901"
        mock_db.fetchone.return_value = {"用户": "damo", "密码": hashed_pw, "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=False):
            resp = client.post(
                "/api/change-password",
                json={"old_password": "wrongold", "new_password": "newpass12345"},
                headers=auth_headers_admin,
            )

        assert resp.status_code == 400
        assert resp.json()["success"] is False
