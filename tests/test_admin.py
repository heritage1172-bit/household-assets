"""Tests for admin endpoints."""


class TestListUsers:
    def test_list_users_admin(self, client, auth_headers_admin, mock_db):
        """Admin can list all users."""
        # require_admin checks role first, then list users
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},  # require_admin check
        ]
        def mock_fetchall_impl():
            return [
                {"用户": "damo", "角色": "admin"},
                {"用户": "member_user", "角色": "member"},
            ]
        mock_db.fetchall.side_effect = mock_fetchall_impl

        resp = client.get("/api/admin/users", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) == 2
        assert data["data"][0]["username"] == "damo"
        assert data["data"][0]["role"] == "admin"
        assert data["data"][1]["role"] == "user"
        assert data["data"][1]["permissions_count"] == 0

    def test_list_users_non_admin_forbidden(self, client, auth_headers_member, mock_db):
        """Non-admin gets 403 on admin endpoints."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}

        resp = client.get("/api/admin/users", headers=auth_headers_member)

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
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            None,
        ]

        resp = client.post(
            "/api/admin/users",
            json={"username": "newuser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        assert resp.json()["success"] is True
        query_args = mock_db.execute.call_args_list[-1][0]
        assert query_args[0] == "INSERT INTO users (用户, 密码, 角色) VALUES (%s, %s, %s)"
        assert query_args[1][0] == "newuser"
        assert query_args[1][2] == "member"

    def test_create_user_duplicate(self, client, auth_headers_admin, mock_db):
        """Creating duplicate user returns 400."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            {"用户": "existinguser"},
        ]

        resp = client.post(
            "/api/admin/users",
            json={"username": "existinguser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        assert resp.json()["success"] is False

    def test_create_user_non_admin_forbidden(self, client, auth_headers_member, mock_db):
        """Non-admin cannot create users."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}

        resp = client.post(
            "/api/admin/users",
            json={"username": "newuser", "password": "newpass123", "role": "user", "permissions": []},
            headers=auth_headers_member,
        )

        assert resp.status_code == 403
        assert resp.json()["success"] is False


class TestUpdateUser:
    def test_update_user_password(self, client, auth_headers_admin, mock_db):
        """Admin can update a user's password."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            {"用户": "targetuser"},
        ]

        resp = client.put(
            "/api/admin/users/targetuser",
            json={"password": "updatedpass123"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        assert resp.json()["success"] is True
        query_args = mock_db.execute.call_args_list[-1][0]
        assert query_args[0] == "UPDATE users SET 密码 = %s WHERE 用户 = %s"
        assert query_args[1][1] == "targetuser"

    def test_update_user_role_maps_user_to_member(self, client, auth_headers_admin, mock_db):
        """Updating a non-admin role should persist as the database member role."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            {"用户": "targetuser"},
        ]

        resp = client.put(
            "/api/admin/users/targetuser",
            json={"role": "user"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        assert resp.json()["success"] is True
        query_args = mock_db.execute.call_args_list[-1][0]
        assert query_args[0] == "UPDATE users SET 角色 = %s WHERE 用户 = %s"
        assert query_args[1] == ("member", "targetuser")

    def test_delete_user_admin(self, client, auth_headers_admin, mock_db):
        """Admin can delete another user."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            {"用户": "deleteme"},
        ]

        resp = client.delete("/api/admin/users/deleteme", headers=auth_headers_admin)

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_self_blocked(self, client, auth_headers_admin, mock_db):
        """Admin cannot delete their own account."""
        mock_db.fetchone.return_value = {"用户": "damo", "角色": "admin"}

        resp = client.delete("/api/admin/users/damo", headers=auth_headers_admin)

        assert resp.status_code == 400
        assert resp.json()["success"] is False

    def test_delete_user_not_found(self, client, auth_headers_admin, mock_db):
        """Deleting nonexistent user returns 404."""
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},
            None,
        ]

        resp = client.delete("/api/admin/users/nonexistent", headers=auth_headers_admin)

        assert resp.status_code == 404
        assert resp.json()["success"] is False

    def test_delete_user_non_admin_forbidden(self, client, auth_headers_member, mock_db):
        """Non-admin cannot delete users."""
        mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}

        resp = client.delete("/api/admin/users/someuser", headers=auth_headers_member)

        assert resp.status_code == 403
        assert resp.json()["success"] is False
