"""后台账户管理接口与页面结构测试。"""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TestAdminAssetAccountsApi:
    def test_list_returns_accounts_with_boolean_flags(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 0}
        mock_db.fetchall.return_value = [
            {"id": 1, "账户": "富途证券", "持有人": "甲", "类型": "券商",
             "是否境外": 1, "is_active": 1},
            {"id": 2, "账户": "中国银行", "持有人": "乙", "类型": "银行",
             "是否境外": 0, "is_active": 1},
            {"id": 3, "账户": "招商永隆", "持有人": "丙", "类型": "银行",
             "是否境外": 1, "is_active": None},
        ]

        response = client.get("/api/admin/asset-accounts", headers=auth_headers_admin)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data[0]["是否境外"] is True
        assert data[1]["是否境外"] is False
        assert data[2]["is_active"] is True
        sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM asset_accounts" in sql

    def test_update_overseas_flag_uses_parameterized_sql(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            {"id": 1, "账户": "富途证券", "持有人": "甲", "类型": "券商",
             "是否境外": 1, "is_active": 1},
        ]

        response = client.patch(
            "/api/admin/asset-accounts/1",
            json={"是否境外": True},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"]["是否境外"] is True
        query, params = next(
            call.args for call in mock_db.execute.call_args_list
            if call.args and call.args[0].startswith("UPDATE asset_accounts")
        )
        assert "是否境外 = %s" in query
        assert params == (1, 1)
        from routes import admin_accounts
        assert admin_accounts.get_db_connection().commit.called

    def test_update_active_flag(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            {"id": 2, "账户": "中国银行", "持有人": "乙", "类型": "银行",
             "是否境外": 0, "is_active": 0},
        ]

        response = client.patch(
            "/api/admin/asset-accounts/2",
            json={"is_active": False},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"]["is_active"] is False

    def test_rejects_empty_update(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 0}

        response = client.patch(
            "/api/admin/asset-accounts/1",
            json={},
            headers=auth_headers_admin,
        )

        assert response.status_code == 400

    def test_rejects_non_admin(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.return_value = {"角色": "member", "token_version": 0}

        response = client.get("/api/admin/asset-accounts", headers=auth_headers_member)

        assert response.status_code == 403

    def test_unknown_account_returns_404(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            None,
        ]

        response = client.patch(
            "/api/admin/asset-accounts/999",
            json={"是否境外": True},
            headers=auth_headers_admin,
        )

        assert response.status_code == 404


class TestAdminAccountsFrontend:
    @staticmethod
    def html(name):
        return (PROJECT_ROOT / "frontend" / name).read_text(encoding="utf-8")

    def test_page_exists_with_required_controls(self):
        html = self.html("admin-accounts.html")
        assert 'data-admin-page="accounts"' in html
        assert 'id="accountTableBody"' in html
        assert "/static/js/admin-accounts.js" in html

    def test_all_admin_pages_link_to_account_management(self):
        names = [
            "admin.html", "admin-trades.html", "admin-codes.html",
            "admin-netvalue.html", "admin-allocations.html",
            "admin-capital.html", "admin-users.html", "admin-accounts.html",
        ]
        for name in names:
            html = self.html(name)
            assert 'href="/admin-accounts.html"' in html, name
            assert 'data-page="accounts"' in html, name

    def test_admin_init_dispatches_accounts_page(self):
        script = (PROJECT_ROOT / "frontend/static/js/admin-init.js").read_text(encoding="utf-8")
        assert "case 'accounts':" in script

    def test_admin_accounts_script_uses_api_and_escapes_text(self):
        script = (PROJECT_ROOT / "frontend/static/js/admin-accounts.js").read_text(encoding="utf-8")
        assert "getAssetAccounts" in script
        assert "updateAssetAccount" in script
        assert "是否境外" in script
        assert "escapeHtml" in script
        assert "bg-blue-50" in script
        assert "fa-globe" in script
