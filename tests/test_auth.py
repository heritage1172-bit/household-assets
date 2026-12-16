"""Tests for authentication endpoints."""

from datetime import timedelta
from unittest.mock import patch

from auth.jwt import create_access_token


class TestLogin:
    def test_login_success(self, client, mock_db):
        """Valid credentials return 200 with token."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {"用户": "test_admin", "密码": hashed_pw, "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200
        assert "token" in data["data"]
        assert data["data"]["username"] == "test_admin"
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
        mock_db.fetchone.return_value = {"用户": "test_admin", "密码": hashed_pw, "角色": "admin", "token_version": 0}

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        query_args = mock_db.execute.call_args_list[0][0]
        assert "SELECT 用户, 密码, 角色" in query_args[0]
        assert "FROM users WHERE 用户 = %s LIMIT 1" in query_args[0]
        assert query_args[1] == ("test_admin",)

    def test_login_failure_wrong_password(self, client, mock_db):
        """Invalid credentials return 401."""
        mock_db.fetchone.return_value = {"用户": "test_admin", "密码": "$2b$12$wronghash", "角色": "admin"}

        with patch("routes.auth.verify_password", return_value=False):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "wrongpassword"})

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
        expired_token = create_access_token(subject="test_admin", expires_delta=timedelta(seconds=-1))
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
        mock_db.fetchone.return_value = {"用户": "test_admin", "角色": "admin", "token_version": 0}

        resp = client.get("/api/me", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "test_admin"
        assert data["data"]["role"] == "admin"
        assert data["data"]["permissions"] == []

    def test_get_current_user_info_member_role_maps_to_user(self, client, auth_headers_member, mock_db):
        """Non-admin database roles are exposed as external role 'user'."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member", "token_version": 0}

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
            {"用户": "test_admin", "角色": "admin", "token_version": 0},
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
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member", "token_version": 0}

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
        mock_db.fetchone.return_value = {"用户": "test_admin", "密码": hashed_pw, "角色": "admin", "token_version": 0}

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
        mock_db.fetchone.return_value = {"用户": "test_admin", "密码": hashed_pw, "角色": "admin", "token_version": 0}

        with patch("routes.auth.verify_password", return_value=False):
            resp = client.post(
                "/api/change-password",
                json={"old_password": "wrongold", "new_password": "newpass12345"},
                headers=auth_headers_admin,
            )

        assert resp.status_code == 400
        assert resp.json()["success"] is False


class TestKickout:
    """Tests for the token_version-based kick-out mechanism."""

    def test_second_login_kicks_out_first(self, client, mock_db):
        """Second login with correct password should succeed and increment token_version."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        # First login: user has no existing token, version = 0
        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": None, "token": None, "token_version": 0,
        }

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        first_token = resp.json()["data"]["token"]

        # Verify the UPDATE set token_version = 1
        update_calls = [c for c in mock_db.execute.call_args_list
                        if "UPDATE users SET token" in str(c[0][0])]
        assert len(update_calls) >= 1
        update_sql = update_calls[-1][0][0]
        assert "token_version = %s" in update_sql

        # Second login (without force): existing valid token → conflict
        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": None, "token": first_token, "token_version": 1,
        }
        mock_db.reset_mock()

        with patch("routes.auth.verify_password", return_value=True):
            resp2 = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["success"] is False
        assert data2["code"] == 409
        assert "其他设备" in data2["message"]

        # Force login: should succeed even with existing valid token
        with patch("routes.auth.verify_password", return_value=True):
            resp3 = client.post("/api/login", json={"username": "test_admin", "password": "anypassword", "force": True})

        assert resp3.status_code == 200
        data3 = resp3.json()
        assert data3["success"] is True
        assert data3["code"] == 200
        assert "token" in data3["data"]

        # Verify the force login sets token_version = 2
        update_calls2 = [c for c in mock_db.execute.call_args_list
                         if "UPDATE users SET token" in str(c[0][0])]
        assert len(update_calls2) >= 1
        update_sql2 = update_calls2[-1][0][0]
        assert "token_version = %s" in update_sql2

    def test_old_version_token_rejected(self, client, mock_db):
        """Token with version lower than DB version should be rejected (401)."""
        from auth.jwt import create_access_token
        from datetime import timedelta

        # Create a token with version 0, but DB has version 1 (meaning kicked)
        old_token = create_access_token(
            subject="test_admin",
            expires_delta=timedelta(hours=1),
            token_version=0
        )

        # Mock _fetch_user_info to return version 1
        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 1}

        resp = client.get("/api/me", headers={"Authorization": f"Bearer {old_token}"})

        assert resp.status_code == 401
        data = resp.json()
        assert "已在其他设备登录" in data.get("message", "")

    def test_current_version_token_accepted(self, client, mock_db):
        """Token with matching version should be accepted."""
        from auth.jwt import create_access_token
        from datetime import timedelta

        # Create a token with version 1, DB also has version 1
        current_token = create_access_token(
            subject="test_admin",
            expires_delta=timedelta(hours=1),
            token_version=1
        )

        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 1}

        resp = client.get("/api/me", headers={"Authorization": f"Bearer {current_token}"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "test_admin"

    def test_token_without_version_still_works(self, client, mock_db):
        """Legacy token without 'ver' claim defaults to 0, works if DB version is 0."""
        from auth.jwt import create_access_token
        from datetime import timedelta

        # Simulate legacy token by creating one without token_version
        # We need to manually build it since create_access_token now always includes 'ver'
        from auth.jwt import SECRET_KEY, ALGORITHM
        from jose import jwt
        from datetime import datetime, timezone

        expire = datetime.now(timezone.utc) + timedelta(hours=1)
        legacy_payload = {"exp": expire, "sub": "test_admin"}
        legacy_token = jwt.encode(legacy_payload, SECRET_KEY, algorithm=ALGORITHM)

        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 0}

        resp = client.get("/api/me", headers={"Authorization": f"Bearer {legacy_token}"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["data"]["username"] == "test_admin"


class TestForceLogin:
    """Tests for the force-login conflict detection."""

    def test_login_no_existing_session_succeeds_without_force(self, client, mock_db):
        """Without an existing token, normal login should succeed."""
        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": None, "token": None, "token_version": 0,
        }

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200
        assert "token" in data["data"]

    def test_login_expired_token_succeeds_without_force(self, client, mock_db):
        """An expired token should not count as active session; login succeeds."""
        from datetime import datetime, timezone, timedelta
        from auth.jwt import SECRET_KEY, ALGORITHM
        from jose import jwt

        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        # Create an expired token
        expire = datetime.now(timezone.utc) - timedelta(hours=1)
        expired_token = jwt.encode(
            {"exp": expire, "sub": "test_admin", "ver": 1},
            SECRET_KEY, algorithm=ALGORITHM
        )

        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": None, "token": expired_token, "token_version": 1,
        }

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["code"] == 200

    def test_login_active_session_returns_conflict(self, client, mock_db):
        """With an active token and no force flag, return 409 conflict."""
        from datetime import datetime, timezone, timedelta
        from auth.jwt import SECRET_KEY, ALGORITHM
        from jose import jwt

        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        # Create a valid (non-expired) token
        expire = datetime.now(timezone.utc) + timedelta(hours=1)
        active_token = jwt.encode(
            {"exp": expire, "sub": "test_admin", "ver": 1},
            SECRET_KEY, algorithm=ALGORITHM
        )

        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": None, "token": active_token, "token_version": 1,
        }

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login", json={"username": "test_admin", "password": "anypassword"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is False
        assert data["code"] == 409
        assert "其他设备" in data["message"]

    def test_force_login_disabled_account_fails(self, client, mock_db):
        """Force login should still fail if account is disabled."""
        from datetime import datetime, timezone, timedelta
        from auth.jwt import SECRET_KEY, ALGORITHM
        from jose import jwt

        hashed_pw = "$2b$12$testhashvaluefortestpurposesonly1234567890123456789012"
        expire = datetime.now(timezone.utc) + timedelta(hours=1)
        active_token = jwt.encode(
            {"exp": expire, "sub": "test_admin", "ver": 1},
            SECRET_KEY, algorithm=ALGORITHM
        )

        mock_db.fetchone.return_value = {
            "用户": "test_admin", "密码": hashed_pw, "角色": "admin",
            "状态": "disabled", "token": active_token, "token_version": 1,
        }

        with patch("routes.auth.verify_password", return_value=True):
            resp = client.post("/api/login",
                             json={"username": "test_admin", "password": "anypassword", "force": True})

        assert resp.status_code == 403
        data = resp.json()
        assert "禁用" in data.get("message", "")
