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


class TestDetailQuery:
    def test_detail_filter_options_reads_candidates_from_rmb_snapshots(self, client, auth_headers_admin, mock_db):
        """Detail filter candidates always come from the RMB snapshot table."""
        mock_db.fetchall.side_effect = [
            [{"账户": "富途证券"}],
            [{"持有人": "胡向方"}],
            [{"投资类型": "配置"}],
            [{"投资子类型": "股票"}],
            [{"代码": "MU"}],
            [{"名称": "美光科技"}],
            [{"代码": "MU", "名称": "美光科技"}],
        ]

        resp = client.post(
            "/api/detail-filter-options",
            json={"account": "富途证券", "portfolioType": "配置"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["accounts"] == ["富途证券"]
        assert data["data"]["holders"] == ["胡向方"]
        assert data["data"]["portfolio_types"] == ["配置"]
        assert data["data"]["portfolio_subtypes"] == ["股票"]
        assert data["data"]["codes"] == ["MU"]
        assert data["data"]["names"] == ["美光科技"]
        assert data["data"]["code_name_map"] == [{"code": "MU", "name": "美光科技"}]

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM daily_asset_snapshots_rmb" in executed_sql
        assert "账户 = %s" in executed_sql
        assert "投资类型 = %s" in executed_sql

    def test_detail_data_queries_rmb_snapshots_with_name_like_and_date_desc(self, client, auth_headers_admin, mock_db):
        """Detail data queries all matching history from the RMB snapshot table."""
        mock_db.fetchall.return_value = [
            {
                "日期": "2024-01-16",
                "账户": "富途证券",
                "持有人": "胡向方",
                "代码": "MU",
                "名称": "美光科技",
                "投资类型": "配置",
                "投资子类型": "股票",
                "清仓次数": 0,
                "计算金额(人民币)": 1000.0,
                "累计收益(人民币)": 100.0,
                "日收益(人民币)": 10.0,
                "年化收益率": 5.0,
                "币种": "人民币",
            }
        ]

        resp = client.post(
            "/api/detail-data",
            json={"name": "美光", "currency": "人民币"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 1000.0
        assert data["data"][0]["清仓次数"] == 0
        assert data["statistics"]["total_records"] == 1
        assert data["statistics"]["total_amount"] == 1000
        assert data["statistics"]["total_return"] == 100
        assert data["statistics"]["daily_profit_sum"] == 10
        assert data["statistics"]["total_income"] == 100

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        executed_params = mock_db.execute.call_args_list[-1].args[1]
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" in executed_sql
        assert "名称 LIKE %s" in executed_sql
        assert "ORDER BY 日期 DESC" in executed_sql
        assert "%美光%" in executed_params

    def test_detail_data_local_currency_uses_local_snapshot_table(self, client, auth_headers_admin, mock_db):
        """Detail data honors the RMB/local currency toggle."""
        mock_db.fetchall.return_value = [
            {
                "日期": "2024-01-16",
                "账户": "富途证券",
                "持有人": "胡向方",
                "代码": "MU",
                "名称": "美光科技",
                "投资类型": "配置",
                "投资子类型": "股票",
                "清仓次数": 0,
                "计算金额(本币)": 100.0,
                "累计收益(本币)": 12.0,
                "日收益(本币)": 2.0,
                "年化收益率(本币)": 6.0,
                "币种": "美元",
            }
        ]

        resp = client.post(
            "/api/detail-data",
            json={"code": "MU", "currency": "本币"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 100.0
        assert data["statistics"]["currency_stats"]["美元"]["total_amount"] == 100

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        executed_params = mock_db.execute.call_args_list[-1].args[1]
        assert "FROM daily_asset_snapshots WHERE 1=1" in executed_sql
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" not in executed_sql
        assert "代码 = %s" in executed_sql
        assert "MU" in executed_params

    def test_detail_data_omitted_currency_defaults_to_rmb_snapshot_table(self, client, auth_headers_admin, mock_db):
        """Detail data defaults missing currency to the RMB snapshot table."""
        mock_db.fetchall.return_value = [
            {
                "日期": "2024-01-16",
                "账户": "富途证券",
                "持有人": "胡向方",
                "代码": "MU",
                "名称": "美光科技",
                "投资类型": "配置",
                "投资子类型": "股票",
                "清仓次数": 0,
                "计算金额(人民币)": 1000.0,
                "累计收益(人民币)": 100.0,
                "日收益(人民币)": 10.0,
                "年化收益率": 5.0,
                "币种": "人民币",
            }
        ]

        resp = client.post(
            "/api/detail-data",
            json={"name": "美光"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 1000.0

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" in executed_sql
        assert "FROM investment_summary" not in executed_sql

    def test_detail_data_invalid_currency_returns_400_without_investment_summary_query(self, client, auth_headers_admin, mock_db):
        """Detail data rejects unsupported currencies before selecting a table."""
        resp = client.post(
            "/api/detail-data",
            json={"name": "美光", "currency": "美元"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM investment_summary" not in executed_sql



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
