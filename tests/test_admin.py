"""Tests for admin endpoints."""


class TestListUsers:
    def test_list_users_admin(self, client, auth_headers_admin, mock_db):
        """Admin can list all users."""
        # require_admin checks role first, then list users
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},  # require_admin check
        ]
        def mock_fetchall_impl():
            return [
                {"用户": "test_admin", "角色": "admin"},
                {"用户": "member_user", "角色": "member"},
            ]
        mock_db.fetchall.side_effect = mock_fetchall_impl

        resp = client.get("/api/admin/users", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) == 2
        assert data["data"][0]["username"] == "test_admin"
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


class TestAdminTrades:
    def test_list_trades_queries_asset_transactions(self, client, auth_headers_admin, mock_db):
        """Admin trades list should query asset_transactions for rows and totals."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
            {"total": 1},
        ]
        mock_db.fetchall.return_value = [
            {"id": 1, "账户": "household", "持有人": "test_admin"},
        ]

        resp = client.post(
            "/api/admin/trades",
            json={"limit": 10, "offset": 0},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        assert payload["total"] == 1
        execute_sql = [call.args[0] for call in mock_db.execute.call_args_list]
        assert any("SELECT * FROM asset_transactions WHERE 1=1" in sql for sql in execute_sql)
        assert any("SELECT COUNT(*) as total FROM asset_transactions WHERE 1=1" in sql for sql in execute_sql)
        assert all("investment_records" not in sql for sql in execute_sql)

    def test_list_trades_filters_by_name(self, client, auth_headers_admin, mock_db):
        """Admin trades list should support an exact 名称 filter."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
            {"total": 1},
        ]
        mock_db.fetchall.return_value = [
            {"id": 1, "账户": "account_a", "持有人": "holder_a", "名称": "腾讯控股"},
        ]

        resp = client.post(
            "/api/admin/trades",
            json={"name": "腾讯控股", "limit": 10, "offset": 0},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        execute_calls = mock_db.execute.call_args_list
        list_sql, list_params = execute_calls[1].args
        count_sql, count_params = execute_calls[2].args
        assert "AND 名称 = %s" in list_sql
        assert "AND 名称 = %s" in count_sql
        assert "腾讯控股" in list_params
        assert "腾讯控股" in count_params

    def test_trade_options_returns_open_snapshot_candidates_and_asset_code_map(self, client, auth_headers_admin, mock_db):
        """Trade options come from open RMB snapshots and asset_codes mappings."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
        ]
        mock_db.fetchall.side_effect = [
            [
                {"账户": "account_b", "持有人": "holder_b", "代码": "000001.SZ", "名称": "平安银行"},
                {"账户": "account_a", "持有人": "holder_a", "代码": "0700.HK", "名称": "腾讯控股"},
                {"账户": "account_a", "持有人": "holder_a", "代码": "0700.HK", "名称": "腾讯控股"},
            ],
            [
                {"代码": "000001.SZ", "名称": "平安银行", "币种": "人民币"},
                {"代码": "0700.HK", "名称": "腾讯控股", "币种": "港币"},
            ],
        ]

        resp = client.get("/api/admin/trade-options", headers=auth_headers_admin)

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        assert payload["data"]["accounts"] == ["account_a", "account_b"]
        assert payload["data"]["holders"] == ["holder_a", "holder_b"]
        assert payload["data"]["codes"] == ["000001.SZ", "0700.HK"]
        assert payload["data"]["names"] == ["平安银行", "腾讯控股"]
        assert payload["data"]["code_name_map"] == [
            {"code": "000001.SZ", "name": "平安银行"},
            {"code": "0700.HK", "name": "腾讯控股"},
        ]
        assert payload["data"]["asset_codes"] == [
            {"代码": "000001.SZ", "名称": "平安银行", "币种": "人民币"},
            {"代码": "0700.HK", "名称": "腾讯控股", "币种": "港币"},
        ]
        executed_sql = [call.args[0] for call in mock_db.execute.call_args_list]
        assert any("FROM daily_asset_snapshots_rmb" in sql and "清仓次数 = 0" in sql for sql in executed_sql)
        assert any("FROM asset_codes" in sql for sql in executed_sql)

    def test_default_trades_use_nearest_common_date_account_holder_combinations(self, client, auth_headers_admin, mock_db):
        """Default trades use market_calendar, RMB snapshot combinations, and latest transaction dates."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
            {"日期": "2026-05-15"},
            {"total": 2},
        ]
        mock_db.fetchall.side_effect = [
            [
                {"账户": "account_a", "持有人": "holder_a"},
                {"账户": "account_b", "持有人": "holder_b"},
            ],
            [
                {"id": 3, "账户": "account_b", "持有人": "holder_b", "日期": "2026-05-13", "代码": "000001.SZ"},
                {"id": 2, "账户": "account_a", "持有人": "holder_a", "日期": "2026-05-14", "代码": "0700.HK"},
            ],
        ]

        resp = client.post(
            "/api/admin/trades-default",
            json={"limit": 20, "offset": 0},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        assert payload["data"] == [
            {"id": 3, "账户": "account_b", "持有人": "holder_b", "日期": "2026-05-13", "代码": "000001.SZ"},
            {"id": 2, "账户": "account_a", "持有人": "holder_a", "日期": "2026-05-14", "代码": "0700.HK"},
        ]
        assert payload["total"] == 2
        executed_sql = [call.args[0] for call in mock_db.execute.call_args_list]
        assert any("FROM market_calendar" in sql and "日期" in sql and "共同交易日 = 1" in sql for sql in executed_sql)
        assert all("SELECT 共同交易日" not in sql for sql in executed_sql)
        assert all("共同交易日期" not in sql for sql in executed_sql)
        assert any("FROM daily_asset_snapshots_rmb" in sql and "日期 = %s" in sql for sql in executed_sql)
        assert any("MAX(日期) AS max_date" in sql and "asset_transactions" in sql for sql in executed_sql)

    def test_default_trades_return_empty_when_no_common_trading_date(self, client, auth_headers_admin, mock_db):
        """Default trades return an empty page when market_calendar has no common date."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
            None,
        ]

        resp = client.post(
            "/api/admin/trades-default",
            json={"limit": 20, "offset": 0},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        assert payload["data"] == []
        assert payload["total"] == 0

    def test_create_trade_inserts_asset_transactions_defaults(self, client, auth_headers_admin, mock_db):
        """Admin trade create should insert into asset_transactions with required defaults."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},
            {"名称": "腾讯控股", "币种": "港币"},
        ]
        mock_db.lastrowid = 99

        resp = client.post(
            "/api/admin/trades/create",
            json={
                "account": "household",
                "holder": "test_admin",
                "code": "0700.HK",
                "date": "2026-05-16",
                "operation": "买入",
                "amount": 50000.0,
                "quantity": 100.0,
                "price": 500.0,
                "fee": 10.0,
                "portfolio_type": "交易",
                "portfolio_subtype": "港股",
                "remark": "test",
            },
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        payload = resp.json()
        assert payload["success"] is True
        assert payload["data"]["id"] == 99

        insert_call = next(
            call for call in mock_db.execute.call_args_list
            if "INSERT INTO asset_transactions" in call.args[0]
        )
        insert_sql, insert_params = insert_call.args
        assert "INSERT INTO asset_transactions" in insert_sql
        assert "investment_records" not in insert_sql
        assert 0 in insert_params
        assert 100.0 in insert_params
        assert insert_params[6] == 0
        assert insert_params[7] == 100.0


class TestCreateUser:
    def test_create_user_admin(self, client, auth_headers_admin, mock_db):
        """Admin can create a new user."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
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
        assert query_args[0] == "INSERT INTO users (用户, 密码, 角色, 状态) VALUES (%s, %s, %s, 'active')"
        assert query_args[1][0] == "newuser"
        assert query_args[1][2] == "member"

    def test_create_user_duplicate(self, client, auth_headers_admin, mock_db):
        """Creating duplicate user returns 400."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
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
            {"用户": "test_admin", "角色": "admin"},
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
            {"用户": "test_admin", "角色": "admin"},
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
            {"用户": "test_admin", "角色": "admin"},
            {"用户": "deleteme"},
            {"binding_count": 0},
        ]

        resp = client.delete("/api/admin/users/deleteme", headers=auth_headers_admin)

        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_user_with_account_ratio_bindings_blocked(self, client, auth_headers_admin, mock_db):
        """Deleting a user used by account ratio bindings returns 400."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
            {"用户": "bounduser"},
            {"binding_count": 2},
        ]

        resp = client.delete("/api/admin/users/bounduser", headers=auth_headers_admin)

        assert resp.status_code == 400
        payload = resp.json()
        assert payload["success"] is False
        assert "账户比例计算" in payload["message"]
        executed_sql = [call.args[0] for call in mock_db.execute.call_args_list]
        assert any("FROM user_account_bindings" in sql for sql in executed_sql)
        assert not any("DELETE FROM users" in sql for sql in executed_sql)

    def test_delete_self_blocked(self, client, auth_headers_admin, mock_db):
        """Admin cannot delete their own account."""
        mock_db.fetchone.return_value = {"用户": "test_admin", "角色": "admin"}

        resp = client.delete("/api/admin/users/test_admin", headers=auth_headers_admin)

        assert resp.status_code == 400
        assert resp.json()["success"] is False

    def test_delete_user_not_found(self, client, auth_headers_admin, mock_db):
        """Deleting nonexistent user returns 404."""
        mock_db.fetchone.side_effect = [
            {"用户": "test_admin", "角色": "admin"},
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
