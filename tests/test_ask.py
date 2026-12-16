"""Tests for the AI ask endpoint."""

from unittest.mock import patch


def test_ask_allows_admin_users(client, auth_headers_admin, mock_db):
    """Admin users can call the AI ask endpoint without data filters."""
    # Role lookup returns admin
    mock_db.fetchone.return_value = {"用户": "test_admin", "角色": "admin"}
    mock_db.fetchall.return_value = [{"名称": "测试资产", "总收益": 123.45}]

    with patch("routes.ask._call_claude", side_effect=[
        "SELECT `名称`, 123.45 AS 总收益 FROM daily_asset_snapshots_rmb LIMIT 1",
        "测试资产收益为123.45元。",
    ]):
        resp = client.post(
            "/api/ask",
            json={"question": "最赚钱的股票有哪些？"},
            headers=auth_headers_admin,
        )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert payload["data"]["answer"] == "测试资产收益为123.45元。"


def test_ask_allows_member_with_bindings(client, auth_headers_member, mock_db):
    """Non-admin users with account bindings can call the AI ask endpoint.

    The generated SQL should include the account-holder filter."""
    # Role lookup returns member
    mock_db.fetchone.side_effect = [
        {"用户": "member_user", "角色": "member"},   # role lookup
        None,  # subsequent fetchone calls (if any)
    ]
    # Bindings lookup returns bindings; SQL execution returns data
    mock_db.fetchall.side_effect = [
        [{"账户": "平安证券", "持有人": "张三", "持有比例": 1.0}],  # user bindings
        [{"名称": "测试基金", "总收益": 500.0}],  # SQL result
    ]

    with patch("routes.ask._call_claude", side_effect=[
        "SELECT `名称`, SUM(`日收益(人民币)`) AS 总收益 FROM daily_asset_snapshots_rmb WHERE (账户, 持有人) IN (('平安证券', '张三')) AND `投资类型` = '交易' GROUP BY `名称` LIMIT 5",
        "您的持仓中测试基金收益最高，为500.00元。",
    ]):
        resp = client.post(
            "/api/ask",
            json={"question": "最赚钱的股票有哪些？"},
            headers=auth_headers_member,
        )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert "测试基金" in payload["data"]["answer"]
    # Verify the SQL includes the filter
    assert "平安证券" in payload["data"]["sql"]
    assert "张三" in payload["data"]["sql"]


def test_ask_member_no_bindings_returns_early(client, auth_headers_member, mock_db):
    """Non-admin users without account bindings get an early response without AI call."""
    # Role lookup returns member
    mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}
    # Bindings lookup returns empty list
    mock_db.fetchall.return_value = []

    with patch("routes.ask._call_claude") as mock_call_claude:
        resp = client.post(
            "/api/ask",
            json={"question": "最赚钱的股票有哪些？"},
            headers=auth_headers_member,
        )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert "未绑定" in payload["data"]["answer"]
    assert payload["data"]["row_count"] == 0
    # AI should NOT be called for users without bindings
    mock_call_claude.assert_not_called()


def test_ask_member_sql_missing_filter_is_rejected(client, auth_headers_member, mock_db):
    """If AI generates SQL without the required (账户, 持有人) filter, it is rejected."""
    # Role lookup returns member
    mock_db.fetchone.return_value = {"用户": "member_user", "角色": "member"}
    # Bindings lookup returns bindings
    mock_db.fetchall.side_effect = [
        [{"账户": "平安证券", "持有人": "张三", "持有比例": 1.0}],  # user bindings
    ]

    # AI generates SQL WITHOUT the filter — this should be caught by _validate_user_access
    with patch("routes.ask._call_claude", return_value="SELECT * FROM daily_asset_snapshots_rmb WHERE `投资类型` = '交易' LIMIT 10"):
        resp = client.post(
            "/api/ask",
            json={"question": "最赚钱的股票有哪些？"},
            headers=auth_headers_member,
        )

    assert resp.status_code == 400
    payload = resp.json()
    assert payload["success"] is False
    assert "权限" in payload["message"] or "过滤" in payload["message"]


def test_ask_member_query_asset_codes_only_is_allowed(client, auth_headers_member, mock_db):
    """Non-admin users can query asset_codes table without the account filter.

    asset_codes doesn't have 账户/持有人 columns, so the access check should pass."""
    # Role lookup returns member
    mock_db.fetchone.side_effect = [
        {"用户": "member_user", "角色": "member"},  # role lookup
        None,
    ]
    # Bindings lookup returns bindings
    mock_db.fetchall.side_effect = [
        [{"账户": "平安证券", "持有人": "张三", "持有比例": 1.0}],  # user bindings
        [{"代码": "000001", "名称": "平安银行", "资产大类": "股票"}],  # SQL result
    ]

    with patch("routes.ask._call_claude", side_effect=[
        "SELECT 代码, 名称, 资产大类 FROM asset_codes WHERE 名称 LIKE '%银行%' LIMIT 5",
        "找到1只银行相关资产：平安银行。",
    ]):
        resp = client.post(
            "/api/ask",
            json={"question": "有哪些银行相关的资产？"},
            headers=auth_headers_member,
        )

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
