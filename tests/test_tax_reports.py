"""纳税统计计算、API 与前端静态结构测试。"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import models.schemas as schemas


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TestTaxStatisticsParams:
    def test_model_exists_and_accepts_current_year_and_optional_filters(self):
        assert hasattr(schemas, "TaxStatisticsParams")
        params = schemas.TaxStatisticsParams(
            year=date.today().year,
            account="海外账户",
            holder="甲",
        )
        assert params.year == date.today().year
        assert params.account == "海外账户"
        assert params.holder == "甲"

    def test_rejects_future_year(self):
        assert hasattr(schemas, "TaxStatisticsParams")
        with pytest.raises(ValueError, match="未来年份"):
            schemas.TaxStatisticsParams(year=date.today().year + 1)


def test_tax_statistics_route_is_registered(client):
    response = client.post("/api/reports/tax-statistics", json={"year": date.today().year})
    assert response.status_code == 401


def trade(row_id, day, operation, amount, quantity=0, *, account="A账户",
          holder="甲", code="ABC", currency="美元", clearance=0, name="ABC公司"):
    return {
        "id": row_id,
        "日期": day,
        "账户": account,
        "持有人": holder,
        "代码": code,
        "名称": name,
        "操作": operation,
        "金额": amount,
        "数量": quantity,
        "币种": currency,
        "清仓次数": clearance,
    }


class TestCalculateTaxStatistics:
    def test_uses_prior_cycle_history_for_sale_and_adds_dividend(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2025-12-01", "买入", 1000, 10),
            trade(2, "2026-03-01", "现金分红", 50),
            trade(3, "2026-06-01", "卖出", 600, 5),
        ]

        result = calculate_tax_statistics(rows, 2026)

        usd = result["currencies"][0]
        assert usd["dividend_income"] == 50.0
        assert usd["sale_profit"] == 75.0
        assert usd["sale_loss"] == 0.0
        assert usd["net_profit"] == 125.0
        assert usd["tax_due"] == 25.0
        sale = next(item for item in result["details"] if item["event_type"] == "卖出")
        assert sale["average_cost"] == 105.0
        assert sale["realized_profit"] == 75.0

    def test_does_not_cross_clearance_cycles(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2025-01-01", "买入", 100, 10, clearance=1),
            trade(2, "2025-02-01", "卖出", 200, 10, clearance=1),
            trade(3, "2026-01-01", "买入", 1000, 10, clearance=0),
            trade(4, "2026-02-01", "卖出", 600, 5, clearance=0),
        ]
        result = calculate_tax_statistics(rows, 2026)
        sale = result["details"][0]
        assert sale["average_cost"] == 100.0
        assert sale["realized_profit"] == 100.0

    def test_reinvested_dividend_changes_cost_but_not_cash_dividend_income(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-02-01", "红利再投", 220, 2),
            trade(3, "2026-03-01", "卖出", 650, 5),
        ]
        result = calculate_tax_statistics(rows, 2026)
        usd = result["currencies"][0]
        assert usd["dividend_income"] == 0.0
        assert usd["sale_profit"] == 141.67

    def test_net_loss_has_no_tax_and_currencies_do_not_offset(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-03-01", "卖出", 400, 5),
            trade(3, "2026-01-01", "买入", 500, 5, account="B账户", currency="港币"),
            trade(4, "2026-03-01", "卖出", 750, 5, account="B账户", currency="港币"),
        ]
        result = calculate_tax_statistics(rows, 2026)
        by_currency = {item["currency"]: item for item in result["currencies"]}
        assert by_currency["美元"]["net_profit"] == -100.0
        assert by_currency["美元"]["tax_due"] == 0.0
        assert by_currency["港币"]["net_profit"] == 250.0
        assert by_currency["港币"]["tax_due"] == 50.0

    def test_currency_tax_sums_account_taxes_without_offsetting_accounts(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, account="盈利账户"),
            trade(2, "2026-02-01", "卖出", 700, 5, account="盈利账户"),
            trade(3, "2026-01-01", "买入", 1000, 10, account="亏损账户"),
            trade(4, "2026-02-01", "卖出", 300, 5, account="亏损账户"),
        ]
        usd = calculate_tax_statistics(rows, 2026)["currencies"][0]
        assert usd["net_profit"] == 0.0
        assert usd["taxable_profit"] == 200.0
        assert usd["tax_due"] == 40.0
        assert sum(account["tax_due"] for account in usd["accounts"]) == 40.0

    def test_account_subtotals_split_by_holder(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, holder="甲"),
            trade(2, "2026-02-01", "卖出", 700, 5, holder="甲"),
            trade(3, "2026-01-01", "买入", 1000, 10, holder="乙"),
            trade(4, "2026-02-01", "卖出", 300, 5, holder="乙"),
        ]
        usd = calculate_tax_statistics(rows, 2026)["currencies"][0]
        by_holder = {account["holder"]: account for account in usd["accounts"]}
        assert len(usd["accounts"]) == 2
        assert by_holder["甲"]["net_profit"] == 200.0
        assert by_holder["甲"]["tax_due"] == 40.0
        assert by_holder["乙"]["net_profit"] == -200.0
        assert by_holder["乙"]["tax_due"] == 0.0
        assert usd["net_profit"] == 0.0
        assert usd["tax_due"] == 40.0

    def test_invalid_sale_is_reported_and_excluded(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [trade(1, "2026-01-01", "卖出", 500, 5)]
        result = calculate_tax_statistics(rows, 2026)
        assert result["invalid_records"] == 1
        assert result["currencies"] == []
        assert result["details"][0]["status"] == "invalid"
        assert result["details"][0]["realized_profit"] is None

    def test_prior_sale_amount_reduces_next_sale_average_cost(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-02-01", "卖出", 600, 5),
            trade(3, "2026-03-01", "卖出", 450, 5),
        ]
        result = calculate_tax_statistics(rows, 2026)
        sales = sorted(
            (item for item in result["details"] if item["event_type"] == "卖出"),
            key=lambda item: item["date"],
        )
        assert sales[0]["average_cost"] == 100.0
        assert sales[0]["realized_profit"] == 100.0
        assert sales[1]["average_cost"] == 80.0
        assert sales[1]["realized_profit"] == 50.0
        assert result["currencies"][0]["sale_profit"] == 150.0

    def test_same_day_cost_events_are_processed_before_sale(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-06-01", "卖出", 650, 5),
            trade(4, "2026-06-01", "买入", 1000, 10),
            trade(3, "2026-06-01", "红利再投", 220, 2),
            trade(2, "2026-06-01", "现金分红", 20),
        ]

        result = calculate_tax_statistics(rows, 2026)

        sale = next(item for item in result["details"] if item["event_type"] == "卖出")
        assert result["invalid_records"] == 0
        assert sale["status"] == "ok"
        assert sale["average_cost"] == 103.333333
        assert sale["realized_profit"] == 133.33

    def test_consolidates_usd_and_hkd_into_rmb_per_account(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, currency="美元"),
            trade(2, "2026-02-01", "卖出", 1100, 10, currency="美元"),
            trade(3, "2026-01-01", "买入", 850, 10, currency="港币"),
            trade(4, "2026-02-01", "卖出", 1100, 10, currency="港币"),
        ]
        rates = {"美元": Decimal("6.6621"), "港币": Decimal("0.8502")}

        result = calculate_tax_statistics(rows, 2026, rates)

        summary = result["account_summaries"][0]
        assert summary["account"] == "A账户"
        assert summary["net_profit"] == 878.76
        assert summary["taxable_profit"] == 878.76
        assert summary["tax_due"] == 175.75
        assert result["total_tax_due"] == 175.75
        assert {item["currency"] for item in summary["currencies"]} == {"美元", "港币"}

    def test_consolidated_account_tax_offsets_loss_across_currencies(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, currency="美元"),
            trade(2, "2026-02-01", "卖出", 1100, 10, currency="美元"),
            trade(3, "2026-01-01", "买入", 1000, 10, currency="港币"),
            trade(4, "2026-02-01", "卖出", 900, 10, currency="港币"),
        ]
        rates = {"美元": Decimal("6.6621"), "港币": Decimal("0.8502")}

        summary = calculate_tax_statistics(rows, 2026, rates)["account_summaries"][0]

        assert summary["net_profit"] == 581.19
        assert summary["taxable_profit"] == 581.19
        assert summary["tax_due"] == 116.24

    def test_missing_exchange_rate_raises_clear_error(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, currency="美元"),
            trade(2, "2026-02-01", "卖出", 1100, 10, currency="美元"),
        ]
        with pytest.raises(ValueError, match="缺少币种「美元」"):
            calculate_tax_statistics(rows, 2026, {})

    def test_ignores_rmb_rows(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "现金分红", 100, currency="人民币"),
            trade(2, "2026-01-02", "现金分红", 50, currency="美元"),
        ]
        result = calculate_tax_statistics(rows, 2026)
        assert [item["currency"] for item in result["currencies"]] == ["美元"]
        assert result["currencies"][0]["dividend_income"] == 50.0


class TestTaxStatisticsApi:
    def test_statistics_queries_history_through_year_end(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "admin"}]
        mock_db.fetchall.side_effect = [
            [
                trade(1, "2025-12-01", "买入", 1000, 10),
                trade(2, "2026-06-01", "卖出", 600, 5),
            ],
            [{"币种": "美元", "汇率": Decimal("6.6621"), "日期": date(2025, 12, 31)}],
        ]

        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026, "account": "A账户", "holder": "甲"},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["data"]["currencies"][0]["sale_profit"] == 100.0
        assert payload["data"]["account_summaries"][0]["net_profit"] == 666.21
        assert payload["data"]["account_summaries"][0]["tax_due"] == 133.24
        assert payload["data"]["rate_date"] == "2026-12-31"
        assert payload["data"]["rates"]["美元"]["date"] == "2025-12-31"
        query, params = next(
            call.args for call in mock_db.execute.call_args_list
            if "FROM asset_transactions" in call.args[0]
        )
        assert "日期 <= %s" in query
        assert "币种 <> '人民币'" in query
        assert "账户 = %s" in query
        assert "持有人 = %s" in query
        assert "JOIN asset_accounts" in query
        assert "是否境外 = 1" in query
        assert "COALESCE(a.is_active, 1) = 1" in query
        assert "ORDER BY t.账户, t.持有人, t.代码, t.清仓次数, t.日期, t.id" in query
        assert params == ("2026-12-31", "A账户", "甲")
        rate_query, rate_params = next(
            call.args for call in mock_db.execute.call_args_list
            if "FROM exchange_rate" in call.args[0]
        )
        assert "日期 <= %s" in rate_query
        assert rate_params == ("2026-12-31", "美元")

    def test_statistics_rejects_missing_exchange_rate(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "admin"}]
        mock_db.fetchall.side_effect = [
            [
                trade(1, "2026-01-01", "买入", 1000, 10, currency="美元"),
                trade(2, "2026-02-01", "卖出", 600, 5, currency="美元"),
            ],
            [],
        ]

        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026},
            headers=auth_headers_admin,
        )

        assert response.status_code == 400
        assert "缺少币种「美元」" in response.json()["message"]

    def test_options_returns_years_and_accounts(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "admin"}]
        mock_db.fetchall.side_effect = [
            [{"year": 2026}, {"year": 2025}],
            [
                {"账户": "A账户", "持有人": "甲"},
                {"账户": "A账户", "持有人": "乙"},
                {"账户": "B账户", "持有人": "乙"},
                {"账户": "B账户", "持有人": ""},
            ],
        ]

        response = client.get(
            "/api/reports/tax-statistics/options",
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"] == {
            "years": [2026, 2025],
            "accounts": ["A账户", "B账户"],
            "holders": ["乙", "甲"],
            "holders_by_account": {
                "A账户": ["乙", "甲"],
                "B账户": ["乙"],
            },
        }
        years_query = next(
            call.args[0] for call in mock_db.execute.call_args_list
            if "SELECT DISTINCT YEAR(t.日期)" in call.args[0]
        )
        assert "YEAR(t.日期) BETWEEN 2000 AND YEAR(CURDATE())" in years_query
        options_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "JOIN asset_accounts" in options_sql
        assert "是否境外 = 1" in options_sql
        options_query = next(
            call.args[0] for call in mock_db.execute.call_args_list
            if "SELECT DISTINCT t.账户, t.持有人" in call.args[0]
        )
        assert "ORDER BY t.账户, t.持有人" in options_query

    def test_member_only_receives_bound_accounts_scaled_by_ratio(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "member"}]
        mock_db.fetchall.side_effect = [
            [{"账户": "A账户", "持有人": "甲", "持有比例": Decimal("0.5")}],
            [
                trade(1, "2026-01-01", "买入", 1000, 10),
                trade(2, "2026-02-01", "卖出", 600, 5),
                trade(3, "2026-01-01", "买入", 2000, 10, account="B账户", holder="乙"),
                trade(4, "2026-02-01", "卖出", 2400, 10, account="B账户", holder="乙"),
            ],
            [{"币种": "美元", "汇率": Decimal("6.6621"), "日期": date(2025, 12, 31)}],
        ]
        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026},
            headers=auth_headers_member,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        usd = data["currencies"][0]
        # 仅有绑定的 A账户/甲 参与统计，盈亏按 50% 持有比例缩放
        assert [account["account"] for account in usd["accounts"]] == ["A账户"]
        assert usd["sale_profit"] == 50.0
        assert data["account_summaries"][0]["net_profit"] == 333.11
        assert data["account_summaries"][0]["tax_due"] == 66.62
        tx_query, tx_params = next(
            call.args for call in mock_db.execute.call_args_list
            if "FROM asset_transactions t" in call.args[0]
        )
        assert "(t.账户, t.持有人) IN ((%s, %s))" in tx_query
        assert tx_params == ("2026-12-31", "A账户", "甲")

    def test_member_without_bindings_receives_empty_statistics(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "member"}]
        mock_db.fetchall.side_effect = [
            [],
            [
                trade(1, "2026-01-01", "买入", 1000, 10),
                trade(2, "2026-02-01", "卖出", 600, 5),
            ],
        ]
        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026},
            headers=auth_headers_member,
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["currencies"] == []
        assert data["details"] == []
        tx_query = next(
            call.args[0] for call in mock_db.execute.call_args_list
            if "FROM asset_transactions t" in call.args[0]
        )
        assert "AND 1=0" in tx_query

    def test_options_filter_accounts_by_member_bindings(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "member"}]
        mock_db.fetchall.side_effect = [
            [{"账户": "A账户", "持有人": "甲", "持有比例": Decimal("0.5")}],
            [{"year": 2026}],
            [{"账户": "A账户", "持有人": "甲"}],
        ]
        response = client.get(
            "/api/reports/tax-statistics/options",
            headers=auth_headers_member,
        )
        assert response.status_code == 200
        assert response.json()["data"]["accounts"] == ["A账户"]
        years_query = next(
            call.args[0] for call in mock_db.execute.call_args_list
            if "SELECT DISTINCT YEAR(t.日期)" in call.args[0]
        )
        assert "(t.账户, t.持有人) IN ((%s, %s))" in years_query


class TestTaxStatisticsFrontend:
    @staticmethod
    def html():
        return (PROJECT_ROOT / "frontend" / "analytics.html").read_text(encoding="utf-8")

    def test_tab_panel_and_controls_exist(self):
        html = self.html()
        assert 'data-tab="taxStatistics"' in html
        assert '>纳税统计</button>' in html
        assert 'id="panel-taxStatistics"' in html
        assert 'id="taxYearSelect"' in html
        assert 'id="taxAccountSelect"' in html
        assert 'id="taxHolderSelect"' in html
        assert 'id="taxSearchBtn"' in html
        assert 'id="taxStatisticsContent"' in html
        assert 'id="taxInvalidWarning"' in html

    def test_tax_explanatory_disclaimer_is_not_shown(self):
        html = self.html()
        assert (
            "仅统计非人民币交易；各币种独立核算，预估税率固定为 20%。"
            "结果用于内部核对，不替代正式税务意见。"
        ) not in html

    def test_frontend_calls_and_renders_tax_api(self):
        html = self.html()
        assert "/api/reports/tax-statistics/options" in html
        assert "/api/reports/tax-statistics" in html
        assert "function initTaxStatisticsTab()" in html
        assert "function loadTaxStatistics()" in html
        assert "function renderTaxStatistics(data)" in html
        assert "无需缴税" in html

    def test_tax_retry_reloads_options_before_statistics(self):
        html = self.html()
        assert (
            "document.getElementById('taxRetryBtn').addEventListener("
            "'click', loadTaxStatisticsOptions);"
        ) in html
        assert (
            "document.getElementById('taxRetryBtn').addEventListener("
            "'click', loadTaxStatistics);"
        ) not in html

    def test_tax_account_options_use_dom_safe_assignments(self):
        html = self.html()
        assert "var accountOption = document.createElement('option');" in html
        assert "accountOption.value = account;" in html
        assert "accountOption.textContent = account;" in html
        assert "accountSelect.appendChild(accountOption);" in html
        assert "'<option value=\"' + escapeHtml(account)" not in html

    def test_holder_filter_and_account_linkage_exist(self):
        html = self.html()
        assert 'id="taxHolderSelect"' in html
        assert '>全部持有人</option>' in html
        assert "function populateTaxHolderOptions(account)" in html
        assert "taxOptions.holders_by_account[account] || []" in html
        assert "taxOptions.holders || []" in html
        assert "accountSelect.addEventListener('change'" in html

    def test_holder_is_reset_and_sent_with_statistics_request(self):
        html = self.html()
        assert "document.getElementById('taxHolderSelect').value = '';" in html
        assert "var holder = document.getElementById('taxHolderSelect').value;" in html
        assert "if (holder) body.holder = holder;" in html

    def test_account_subtotals_show_account_and_holder(self):
        html = self.html()
        assert "账户 / 持有人" in html
        assert "escapeHtml(account.holder)" in html

    def test_tax_note_uses_per_account_sum(self):
        html = self.html()
        assert "币种表内税额仅为原币参考" in html
        assert "币种税额按全部账户净盈利合并计算" not in html

    def test_account_summary_uses_rmb_and_keeps_original_currency_note(self):
        html = self.html()
        assert "账户综合（人民币）" in html
        assert "'人民币': '¥'" in html
        assert "下列币种汇总为原币参考" in html
        assert "实际缴税以账户综合表为准" in html

    def test_tax_money_is_rounded_to_integer(self):
        html = self.html()
        assert "minimumFractionDigits: 0" in html
        assert "maximumFractionDigits: 0" in html
        assert "minimumFractionDigits: 2" not in html
        assert "maximumFractionDigits: 2" not in html

    def test_tax_money_escapes_unknown_currency_symbol_before_html_rendering(self):
        html = self.html()
        assert "var safeSymbol = escapeHtml(taxCurrencySymbol(currency));" in html
        assert "return sign + safeSymbol + Math.abs(number).toLocaleString" in html
        assert "return sign + taxCurrencySymbol(currency) + Math.abs(number)" not in html

    def test_tax_statistics_ignores_stale_requests(self):
        html = self.html()
        assert "var taxStatisticsRequestSequence = 0;" in html
        assert "var requestId = ++taxStatisticsRequestSequence;" in html
        assert html.count(
            "if (requestId !== taxStatisticsRequestSequence) return;"
        ) >= 2
        assert (
            "if (requestId === taxStatisticsRequestSequence) {\n"
            "                    loadingEl.classList.add('hidden');\n"
            "                }"
        ) in html

    def test_tax_options_ignores_stale_responses(self):
        html = self.html()
        assert "var taxOptionsRequestSequence = 0;" in html
        assert "var requestId = ++taxOptionsRequestSequence;" in html
        assert html.count(
            "if (requestId !== taxOptionsRequestSequence) return;"
        ) >= 2
