"""Tests for investment data endpoints."""

from unittest.mock import patch


class TestInitData:
    def test_init_data_admin(self, client, auth_headers_admin, mock_db):
        """Admin sees all accounts and holders."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_role_from_db (called first via get_user_permissions)
            {  # GROUP_CONCAT merged query result
                "accounts": "富途证券||华宝证券",
                "holders": "胡向方||张虹",
                "names": "腾讯控股",
                "portfolio_types": "股票",
                "portfolio_subtypes": "",
                "currencies": "人民币||美元",
                "max_date": "2024-01-15",
                "available_dates": "2024-01-15",
            },
        ]

        resp = client.get("/api/init", headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]["accounts"]) == 2
        assert data["data"]["user_role"] == "admin"

    def test_init_data_member_still_sees_all_accounts(self, client, auth_headers_member, mock_db):
        """Non-admin users still see all investment data under the new role model."""
        mock_db.fetchone.side_effect = [
            {"角色": "member"},  # get_user_role_from_db (called first via get_user_permissions)
            {  # GROUP_CONCAT merged query result (with ratio filtering)
                "accounts": "富途证券||华宝证券",
                "holders": "胡向方||张虹",
                "names": "腾讯控股",
                "portfolio_types": "股票",
                "portfolio_subtypes": "",
                "currencies": "人民币||美元",
                "max_date": "2024-01-15",
                "available_dates": "2024-01-15",
            },
        ]
        # get_user_ratios is called for non-admin; patch it to return valid ratios
        mock_db.fetchall.return_value = [
            {"账户": "富途证券", "持有人": "胡向方", "持有比例": "1.0"},
            {"账户": "华宝证券", "持有人": "张虹", "持有比例": "1.0"},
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
        mock_db.fetchall.side_effect = [
            [{"日期": "2024-01-15", "账户": "富途证券", "持有人": "胡向方", "代码": "00700", "名称": "腾讯控股", "计算金额": 100000.0}],
        ]
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},     # get_user_role_from_db (called first via get_user_permissions)
            {"total_income": 0},  # _batch_calc_total_income → calc_total_income_for_combination
        ]

        with patch("routes.holdings.get_user_ratios", return_value={}):
            resp = client.post("/api/data", json={"date": "2024-01-15", "account": "富途证券"}, headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["data"]) == 1
        assert data["data"][0]["代码"] == "00700"
        assert data["statistics"]["holding_profit"] == 0
        assert "total_income" in data["statistics"]


    def test_data_query_local_currency_uses_holding_profit_in_currency_stats(self, client, auth_headers_admin, mock_db):
        """Local-currency holding query returns holding_profit keys for grouped stats."""
        mock_db.fetchall.side_effect = [
            [
                {
                    "日期": "2024-01-15",
                    "账户": "富途证券",
                    "持有人": "胡向方",
                    "代码": "00700",
                    "名称": "腾讯控股",
                    "计算金额(本币)": 100.0,
                    "累计收益(本币)": 20.0,
                    "日收益(本币)": 5.0,
                    "年化收益率(本币)": 10.0,
                    "币种": "美元",
                }
            ],
            [],  # calc_total_income_by_currency returns empty for no income data
        ]
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},     # get_user_role_from_db
            {"total_income": 9.0},  # _batch_calc_total_income
        ]

        with patch("routes.holdings.get_user_ratios", return_value={}):
            resp = client.post(
                "/api/data",
                json={"date": "2024-01-15", "currency": "本币"},
                headers=auth_headers_admin,
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["statistics"]["holding_profit"] == 20
        assert data["statistics"]["currency_stats"]["美元"]["holding_profit"] == 20
        assert "total_income" in data["statistics"]
        assert "total_income" in data["statistics"]["currency_stats"]["美元"]

    def test_data_query_no_auth(self, client):
        """Unauthenticated request returns 401."""
        resp = client.post("/api/data", json={"date": "2024-01-15"})
        assert resp.status_code == 401
        assert resp.json()["success"] is False


class TestDetailQuery:
    def test_detail_filter_options_reads_candidates_from_rmb_snapshots(self, client, auth_headers_admin, mock_db):
        """Detail filter candidates always come from the RMB snapshot table."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_permissions → get_user_role_from_db
        ]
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

    def test_detail_data_queries_rmb_page_with_sql_aggregates_and_sort(self, client, auth_headers_admin, mock_db):
        """Detail data returns one sorted page and aggregate stats for all matches."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_permissions → get_user_role_from_db
            {  # aggregate stats query result
                "total_records": 3,
                "total_amount": 6000.0,
                "holding_profit": 600.0,
                "daily_profit_sum": 60.0,
            },
        ]
        mock_db.fetchall.side_effect = [
            [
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
            ],
        ]

        with patch("routes.detail_query.get_user_ratios", return_value={}):
            resp = client.post(
                "/api/detail-data",
                json={
                    "name": "美光",
                    "currency": "人民币",
                    "page": 2,
                    "pageSize": 1,
                    "sortField": "日收益",
                    "sortDirection": "asc",
                },
                headers=auth_headers_admin,
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 1000.0
        assert data["statistics"] == {
            "total_records": 3,
            "total_amount": 6000,
            "holding_profit": 600,
            "daily_profit_sum": 60,
            "daily_return_rate": 1.01,
            "currency_stats": {},
        }
        assert data["pagination"] == {
            "page": 2,
            "pageSize": 1,
            "totalRecords": 3,
            "totalPages": 3,
        }

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        row_query_call = next(call for call in reversed(mock_db.execute.call_args_list) if "LIMIT %s OFFSET %s" in call.args[0])
        row_query = row_query_call.args[0]
        row_params = row_query_call.args[1]
        assert "COUNT(*) AS total_records" in executed_sql
        assert "SUM(`计算金额(人民币)`" in executed_sql
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" in executed_sql
        assert "名称 LIKE %s" in executed_sql
        assert "ORDER BY `日收益(人民币)` ASC" in row_query
        assert "LIMIT %s OFFSET %s" in row_query
        assert row_params[-2:] == (1, 1)

    def test_detail_data_local_currency_uses_local_snapshot_table_and_grouped_stats(self, client, auth_headers_admin, mock_db):
        """Local-currency detail data returns grouped currency stats from SQL aggregates."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_permissions → get_user_role_from_db
            {  # aggregate stats query result
                "total_records": 2,
                "total_amount": 300.0,
                "holding_profit": 30.0,
                "daily_profit_sum": 6.0,
            },
        ]
        mock_db.fetchall.side_effect = [
            [
                {
                    "币种": "美元",
                    "total_amount": 100.0,
                    "holding_profit": 12.0,
                    "daily_profit_sum": 2.0,
                },
                {
                    "币种": "港币",
                    "total_amount": 200.0,
                    "holding_profit": 18.0,
                    "daily_profit_sum": 4.0,
                },
            ],
            [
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
            ],
            [],
        ]

        with patch("routes.detail_query.get_user_ratios", return_value={}):
            resp = client.post(
                "/api/detail-data",
                json={"code": "MU", "currency": "本币"},
                headers=auth_headers_admin,
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 100.0
        assert data["statistics"]["total_records"] == 2
        assert data["statistics"]["currency_stats"]["美元"]["total_amount"] == 100
        assert data["statistics"]["currency_stats"]["港币"]["holding_profit"] == 18
        assert "total_income" not in data["statistics"]
        assert "total_income" not in data["statistics"]["currency_stats"]["美元"]
        assert data["pagination"] == {
            "page": 1,
            "pageSize": 100,
            "totalRecords": 2,
            "totalPages": 1,
        }

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        row_query_call = next(call for call in reversed(mock_db.execute.call_args_list) if "LIMIT %s OFFSET %s" in call.args[0])
        row_query = row_query_call.args[0]
        row_params = row_query_call.args[1]
        assert "FROM daily_asset_snapshots WHERE 1=1" in executed_sql
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" not in executed_sql
        assert "GROUP BY 币种" in executed_sql
        assert "代码 = %s" in executed_sql
        assert "MU" in row_params
        assert row_params[-2:] == (100, 0)

    def test_detail_data_omitted_currency_defaults_to_rmb_snapshot_table(self, client, auth_headers_admin, mock_db):
        """Detail data defaults missing currency to the RMB snapshot table."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_permissions → get_user_role_from_db
            {  # aggregate stats query result
                "total_records": 1,
                "total_amount": 1000.0,
                "holding_profit": 100.0,
                "daily_profit_sum": 10.0,
            },
        ]
        mock_db.fetchall.side_effect = [
            [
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
            ],
            [],
        ]

        with patch("routes.detail_query.get_user_ratios", return_value={}):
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
        assert "FROM daily_asset_snapshots " not in executed_sql

    def test_detail_data_invalid_currency_returns_400(self, client, auth_headers_admin, mock_db):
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
        assert "FROM daily_asset_snapshots " not in executed_sql

    def test_detail_data_invalid_sort_field_returns_400(self, client, auth_headers_admin, mock_db):
        """Detail data rejects unsupported sort fields before querying data."""
        resp = client.post(
            "/api/detail-data",
            json={"sortField": "不存在字段"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
        assert "不支持的排序字段" in data["message"]

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM daily_asset_snapshots" not in executed_sql



class TestStats:
    def test_stats_endpoint(self, client, auth_headers_admin, mock_db):
        """Stats endpoint returns aggregated data."""
        mock_db.fetchone.side_effect = [
            {"角色": "admin"},  # get_user_permissions → get_user_role_from_db
        ]
        mock_db.fetchall.side_effect = [
            [{"日期": "2024-01-15"}],
            [{"日期": "2024-01-15", "账户": "富途证券", "持有人": "胡向方", "收益": "1000.0"}],
        ]

        with patch("routes.holdings.get_user_ratios", return_value={}):
            resp = client.post(
                "/api/daily-收益",
                json={"start_date": "2024-01-01", "end_date": "2024-01-31"},
                headers=auth_headers_admin,
            )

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
            {"角色": "admin"},      # get_user_permissions → get_user_role_from_db
            {"total_income": 0},   # _batch_calc_total_income
        ]

        resp = client.post("/api/data", json={"date": "2099-01-01"}, headers=auth_headers_admin)

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"] == []

    def test_detail_data_rejects_invalid_page(self, client, auth_headers_admin):
        """Detail data page must be at least 1."""
        resp = client.post(
            "/api/detail-data",
            json={"page": 0, "pageSize": 100},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False

    def test_detail_data_rejects_invalid_page_size(self, client, auth_headers_admin):
        """Detail data page size is bounded to prevent large responses."""
        resp = client.post(
            "/api/detail-data",
            json={"page": 1, "pageSize": 501},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False

    def test_detail_data_rejects_invalid_sort_direction(self, client, auth_headers_admin):
        """Detail data sort direction must be asc or desc."""
        resp = client.post(
            "/api/detail-data",
            json={"sortField": "日期", "sortDirection": "sideways"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
