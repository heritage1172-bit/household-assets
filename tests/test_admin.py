"""Tests for admin endpoints."""


class TestListUsers:
    def test_list_users_admin(self, client, auth_headers_admin, mock_db):
        """Admin can list all users."""
        mock_db.fetchall.return_value = [
            {"账号": "damo"},
            {"账号": "huxf"},
        ]
        resp = client.get("/api/admin/users", headers=auth_headers_admin)
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) == 2
        assert data["data"][0]["username"] == "damo"

    def test_list_users_non_admin_forbidden(self, client, auth_headers_restricted):
        """Non-admin gets 403 on admin endpoints."""
        resp = client.get("/api/admin/users", headers=auth_headers_restricted)
        assert resp.status_code == 403
        assert resp.json()["success"] is False

    def test_list_users_no_auth(self, client):
        """Unauthenticated request returns 401."""
        resp = client.get("/api/admin/users")
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestCreateUser:
    def test_create_user_admin(self, client, auth_headers_admin, mock_db):
        """Admin can create a new user."""
        mock_db.fetchone.side_effect = [None, None]  # not exists, insert ok
        resp = client.post(
            "/api/admin/users",
            json={"username": "newuser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_create_user_duplicate(self, client, auth_headers_admin, mock_db):
        """Creating duplicate user returns 400."""
        mock_db.fetchone.return_value = {"账号": "existinguser"}
        resp = client.post(
            "/api/admin/users",
            json={"username": "existinguser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 400
        assert resp.json()["success"] is False

    def test_create_user_non_admin_forbidden(self, client, auth_headers_restricted):
        """Non-admin cannot create users."""
        resp = client.post(
            "/api/admin/users",
            json={"username": "newuser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_restricted,
        )
        assert resp.status_code == 403
        assert resp.json()["success"] is False


class TestUpdateUser:
    def test_update_user_password(self, client, auth_headers_admin, mock_db):
        """Admin can update a user's password."""
        mock_db.fetchone.return_value = {"账号": "targetuser"}
        resp = client.put(
            "/api/admin/users/targetuser",
            json={"password": "updatedpass123"},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_update_user_not_found(self, client, auth_headers_admin, mock_db):
        """Updating nonexistent user returns 404."""
        mock_db.fetchone.return_value = None
        resp = client.put(
            "/api/admin/users/nonexistent",
            json={"password": "updatedpass123"},
            headers=auth_headers_admin,
        )
        assert resp.status_code == 404
        assert resp.json()["success"] is False


class TestDeleteUser:
    def test_delete_user_admin(self, client, auth_headers_admin, mock_db):
        """Admin can delete another user."""
        mock_db.fetchone.return_value = {"账号": "deleteme"}
        resp = client.delete("/api/admin/users/deleteme", headers=auth_headers_admin)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_self_blocked(self, client, auth_headers_admin, mock_db):
        """Admin cannot delete their own account."""
        mock_db.fetchone.return_value = {"账号": "damo"}
        resp = client.delete("/api/admin/users/damo", headers=auth_headers_admin)
        assert resp.status_code == 400
        assert resp.json()["success"] is False

    def test_delete_user_not_found(self, client, auth_headers_admin, mock_db):
        """Deleting nonexistent user returns 404."""
        mock_db.fetchone.return_value = None
        resp = client.delete("/api/admin/users/nonexistent", headers=auth_headers_admin)
        assert resp.status_code == 404
        assert resp.json()["success"] is False

    def test_delete_user_non_admin_forbidden(self, client, auth_headers_restricted):
        """Non-admin cannot delete users."""
        resp = client.delete("/api/admin/users/someuser", headers=auth_headers_restricted)
        assert resp.status_code == 403
        assert resp.json()["success"] is False
