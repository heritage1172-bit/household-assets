"""Tests for investment data endpoints."""


class TestInitData:
    def test_init_data_admin(self, client, auth_headers_admin, mock_db):
        """Admin sees all accounts and holders."""
        mock_db.fetchall.side_effect = [
            [{"账户": "富途证券"}, {"账户": "华宝证券"}],
            [{"持有人": "胡向方"}, {"持有人": "张虹"}],
            [{"名称": "腾讯控股"}],
            [{"投资类型": "股票"}],
        ]
        mock_db.fetchone.side_effect = [
            {"max_date": "2024-01-15"},
            {"用户": "damo", "角色": "admin"},
        ]

        resp = client.get("/api/init", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]["accounts"]) == 2
        assert data["data"]["user_role"] == "admin"

    def test_init_data_member_still_sees_all_accounts(self, client, auth_headers_member, mock_db):
        """Non-admin users still see all investment data under the new role model."""
        mock_db.fetchall.side_effect = [
            [{"账户": "富途证券"}, {"账户": "华宝证券"}],
            [{"持有人": "胡向方"}, {"持有人": "张虹"}],
            [{"名称": "腾讯控股"}],
            [{"投资类型": "股票"}],
        ]
        mock_db.fetchone.side_effect = [
            {"max_date": "2024-01-15"},
            {"用户": "member_user", "角色": "member"},
        ]

        resp = client.get("/api/init", headers=auth_headers_member)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]["accounts"]) == 2
        assert data["data"]["user_role"] == "user"


class TestDataQuery:
    def test_data_query_with_filter(self, client, auth_headers_admin, mock_db):
        """Query with date filter returns matching records."""
        mock_db.fetchall.return_value = [
            {"日期": "2024-01-15", "账户": "富途证券", "持有人": "胡向方", "代码": "00700", "名称": "腾讯控股", "计算金额": 100000.0}
        ]
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},  # get_user_role_from_db
            {"total_income": 0},
            {"total_income": 0},
            {"total_income": 0},
        ]

        resp = client.post("/api/data", json={"date": "2024-01-15", "account": "富途证券"}, headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) == 1
        assert data["data"][0]["代码"] == "00700"

    def test_data_query_no_auth(self, client):
        """Unauthenticated request returns 401."""
        resp = client.post("/api/data", json={"date": "2024-01-15"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestStats:
    def test_stats_endpoint(self, client, auth_headers_admin, mock_db):
        """Stats endpoint returns aggregated data."""
        mock_db.fetchall.side_effect = [
            [{"日期": "2024-01-15"}],
            [{"日期": "2024-01-15", "收益": "1000.0"}],
        ]
        mock_db.fetchone.return_value = {"用户": "damo", "角色": "admin"}

        resp = client.post("/api/daily-收益", json={"start_date": "2024-01-01", "end_date": "2024-01-31"}, headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "data" in data


class TestValidation:
    def test_invalid_date_format(self, client, auth_headers_admin):
        """Invalid date format returns 400 with validation error."""
        resp = client.post("/api/data", json={"date": "2024/01/15"}, headers=auth_headers_admin)
        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
        assert data["code"] == 400

    def test_future_date_rejected(self, client, auth_headers_admin, mock_db):
        """Valid format but no data returns empty list (not error)."""
        mock_db.fetchall.return_value = []
        mock_db.fetchone.side_effect = [
            {"用户": "damo", "角色": "admin"},  # get_user_role_from_db
            {"total_income": 0},
            {"total_income": 0},
            {"total_income": 0},
        ]

        resp = client.post("/api/data", json={"date": "2099-01-01"}, headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"] == []
