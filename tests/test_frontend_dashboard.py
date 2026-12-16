"""Static checks for the dashboard frontend."""

import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# ---------- Holdings page (was dashboard.html) ----------
DASHBOARD_HTML = PROJECT_ROOT / "frontend" / "holdings.html"
DASHBOARD_SCRIPT_FILES = [
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-utils.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-filters.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-sorting.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-holdings.js",
]

# ---------- Transactions / detail-query page ----------
TRANSACTIONS_HTML = PROJECT_ROOT / "frontend" / "transactions.html"
DETAIL_SCRIPT_FILES = [
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-utils.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-sorting.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-detail-table.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-detail.js",
]

# ---------- Shared ----------
DASHBOARD_TABLES_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "tables.js"
AUTH_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "auth.js"
SHARED_CSS = PROJECT_ROOT / "frontend" / "static" / "css" / "shared.css"
SHELL_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-shell.js"
AI_CHAT_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "dashboard-ai-chat.js"


class TestDashboardFrontend(unittest.TestCase):
    def read_dashboard_logic(self):
        return "\n".join(path.read_text(encoding="utf-8") for path in DASHBOARD_SCRIPT_FILES)

    def read_detail_logic(self):
        return "\n".join(path.read_text(encoding="utf-8") for path in DETAIL_SCRIPT_FILES)

    def extract_inline_scripts(self, html):
        scripts = []
        search_from = 0
        while True:
            start = html.find("<script", search_from)
            if start == -1:
                return scripts
            start_end = html.find(">", start)
            end = html.find("</script>", start_end)
            if start_end == -1 or end == -1:
                return scripts
            tag = html[start:start_end]
            if "src=" not in tag:
                scripts.append(html[start_end + 1:end])
            search_from = end + len("</script>")

    def extract_function_containing(self, html, needle):
        call_index = html.index(needle)
        async_start = html.rfind("async function ", 0, call_index)
        function_start = html.rfind("function ", 0, call_index)
        start = max(async_start, function_start)
        if start == -1:
            return html[call_index:]

        brace_start = html.find("{", start)
        if brace_start == -1:
            return html[start:]

        depth = 0
        for index in range(brace_start, len(html)):
            if html[index] == "{":
                depth += 1
            elif html[index] == "}":
                depth -= 1
                if depth == 0:
                    return html[start:index + 1]
        return html[start:]

    # ---------------------- Holdings page tests ----------------------

    def test_detail_table_heading_uses_holding_detail_copy(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("持仓明细数据", html)
        self.assertNotIn("投资明细数据", html)

    def test_dashboard_defaults_to_daily_profit_descending_sort(self):
        js = self.read_dashboard_logic()

        self.assertIn("const DEFAULT_SORT_RULE = { field: '日收益', direction: 'desc' };", js)
        self.assertIn("let currentSortRule = { ...DEFAULT_SORT_RULE };", js)
        self.assertNotIn("let currentSortRule = getDefaultSortRule();", js)

    def test_clicking_headers_replaces_sort_field_and_starts_descending(self):
        js = self.read_dashboard_logic()

        self.assertIn("function updateSortRuleForField(field)", js)
        self.assertIn("currentSortRule = { field, direction: 'desc' };", js)
        self.assertIn("currentSortRule.direction = currentSortRule.direction === 'desc' ? 'asc' : 'desc';", js)
        self.assertNotIn("currentSortRules.push", js)

    def test_holding_table_stays_inside_page(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn('id="statisticsSection"', html)
        self.assertIn('id="dataSection"', html)
        self.assertIn('id="dataTableBody"', html)
        self.assertIn('class="sortable-header"', html)

    def test_sort_indicators_show_only_active_direction(self):
        js = self.read_dashboard_logic()
        update_indicators = self.extract_function_containing(js, "#mainContent .sort-indicator")

        self.assertIn("indicator.textContent = '';", update_indicators)
        self.assertIn("const arrow = currentSortRule.direction === 'asc' ? '↑' : '↓';", update_indicators)
        self.assertIn("indicator.textContent = arrow;", update_indicators)
        self.assertIn("indicator.classList.add('active');", update_indicators)
        self.assertNotIn("${index + 1}", update_indicators)

    def test_holding_table_uses_table_container_with_sticky_headers(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        css = SHARED_CSS.read_text(encoding="utf-8")

        self.assertIn('class="table-container"', html)
        self.assertIn(".table-container thead th", css)
        self.assertIn("position: sticky;", css)
        self.assertIn("top: 0;", css)

    def test_search_results_are_sorted_before_table_rendering(self):
        js = self.read_dashboard_logic()

        self.assertIn("currentFilteredData = applyCurrentSorting(filteredData);", js)
        self.assertIn("updateTable(currentFilteredData);", js)

    def test_holding_profit_uses_dedicated_field_name(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        dashboard_js = self.read_dashboard_logic()
        js = DASHBOARD_TABLES_JS.read_text(encoding="utf-8")

        self.assertIn("holding_profit", dashboard_js)
        self.assertIn("holding_profit", js)
        self.assertNotIn("stats.total_return", html)
        self.assertNotIn("stats.total_return", dashboard_js)
        self.assertNotIn("stats.total_return", js)
        self.assertNotIn("total_return_by_currency", html)
        self.assertNotIn("total_return_by_currency", dashboard_js)

    def test_tables_module_uses_same_single_column_sorting(self):
        js = DASHBOARD_TABLES_JS.read_text(encoding="utf-8")

        self.assertIn("let currentSortRule =", js)
        self.assertIn("function updateSortRuleForField(field)", js)
        self.assertIn("currentSortRule = { field, direction: 'desc' };", js)
        self.assertIn("const arrow = currentSortRule.direction === 'asc' ? '↑' : '↓';", js)
        self.assertIn("indicator.textContent = arrow;", js)
        self.assertNotIn("currentSortRules.push", js)

    def test_date_picker_preserves_current_currency_when_refreshing_filters(self):
        js = self.read_dashboard_logic()

        self.assertIn("getFiltersByDate(dateStr, '', '', window.currentCurrency).then(", js)
        self.assertNotIn("getFiltersByDate(dateStr);", js)

    def test_shared_api_filter_helper_accepts_currency(self):
        js = (PROJECT_ROOT / "frontend" / "static" / "js" / "api.js").read_text(encoding="utf-8")

        self.assertIn("async function getFiltersByDate(date, portfolioType = '', portfolioSubtype = '', currency = '')", js)
        self.assertIn("const requestBody = { date };", js)
        self.assertIn("requestBody.portfolioType = portfolioType;", js)
        self.assertIn("requestBody.portfolioSubtype = portfolioSubtype;", js)
        self.assertIn("requestBody.currency = currency;", js)

    def test_auth_uses_activity_based_low_frequency_token_refresh(self):
        js = AUTH_JS.read_text(encoding="utf-8")

        self.assertIn("const SESSION_TIMEOUT_MS = 60 * 60 * 1000;", js)
        self.assertIn("const TOKEN_REFRESH_THRESHOLD = 10 * 60 * 1000;", js)
        self.assertIn("const TOKEN_REFRESH_MIN_INTERVAL = 5 * 60 * 1000;", js)
        self.assertIn("const CHECK_INTERVAL_MS = 30 * 1000;", js)
        self.assertIn("const LAST_ACTIVITY_KEY = 'lastActivity';", js)
        self.assertIn("['click', 'keydown', 'scroll', 'mousemove'].forEach", js)
        self.assertIn("Date.now() - lastActivity > SESSION_TIMEOUT_MS", js)
        self.assertIn("tokenExpiresAt - Date.now() < TOKEN_REFRESH_THRESHOLD", js)
        self.assertIn("now - lastRefreshAttempt < TOKEN_REFRESH_MIN_INTERVAL", js)
        self.assertIn("fetch('/api/refresh'", js)
        self.assertIn("localStorage.setItem(TOKEN_EXPIRES_KEY, newExpiresAt.toString());", js)

    def test_currency_switch_preserves_existing_holding_filters(self):
        js = self.read_dashboard_logic()
        reload_start = js.index("async function reloadDataWithCurrency()")
        reload_end = js.index("function initHoldingsPage", reload_start)
        reload_function = js[reload_start:reload_end]

        self.assertIn("const currentAccount = document.getElementById('accountFilter').value;", reload_function)
        self.assertIn("const currentHolder = document.getElementById('holderFilter').value;", reload_function)
        self.assertIn("restoreDropdownValue('accountFilter', currentAccount);", reload_function)
        self.assertIn("restoreDropdownValue('holderFilter', currentHolder);", reload_function)
        self.assertNotIn("document.getElementById('accountFilter').value = '';", reload_function)
        self.assertNotIn("document.getElementById('holderFilter').value = '';", reload_function)

    def test_shared_table_header_style_is_sticky(self):
        css = SHARED_CSS.read_text(encoding="utf-8")

        self.assertIn(".table-container thead th", css)
        self.assertIn("position: sticky;", css)
        self.assertIn("top: 0;", css)

    def test_dashboard_navigation_links(self):
        shell_js = SHELL_JS.read_text(encoding="utf-8")

        self.assertIn("收益查询", shell_js)
        self.assertIn("仓位查询", shell_js)
        self.assertIn("明细查询", shell_js)
        self.assertIn("统计分析", shell_js)
        self.assertIn('data-shell-page="holdings"', shell_js)
        self.assertIn('data-shell-page="positions"', shell_js)
        self.assertIn('data-shell-page="transactions"', shell_js)
        self.assertNotIn(">投资明细<", shell_js)

    def test_enter_key_triggers_search(self):
        js = self.read_dashboard_logic()

        self.assertIn("document.documentElement.getAttribute('data-dashboard-page')", js)
        self.assertIn("searchDetailData();", js)
        self.assertIn("searchData();", js)

    def test_local_api_base_uses_window_origin(self):
        js = self.read_dashboard_logic()
        holdings_html = DASHBOARD_HTML.read_text(encoding="utf-8")
        self.assertIn("detectApiBaseUrl", js)
        self.assertNotIn("apiBaseUrl = 'http://localhost:8000'", js)
        self.assertNotIn("apiBaseUrl = 'http://localhost:8000'", holdings_html)

    def test_shared_api_helper_uses_window_origin_locally(self):
        api_js = (PROJECT_ROOT / "frontend" / "static" / "js" / "api.js").read_text(encoding="utf-8")
        self.assertIn("window.location.origin", api_js)
        self.assertNotIn("apiBaseUrl = 'http://localhost:8000'", api_js)

    def test_ai_chat_is_available_to_all_authenticated_users(self):
        shell_js = SHELL_JS.read_text(encoding="utf-8")
        ai_js = AI_CHAT_JS.read_text(encoding="utf-8")
        ask_py = (PROJECT_ROOT / "backend" / "routes" / "ask.py").read_text(encoding="utf-8")

        # AI chat HTML is injected dynamically by dashboard-shell.js
        self.assertIn('id="aiChatFab"', shell_js)
        self.assertIn('id="aiChatDialog"', shell_js)

        # 所有已登录用户都可以使用，后端按账户权限过滤数据
        self.assertIn("if (!getUserRole()) {", ai_js)
        self.assertNotIn("getUserRole() === 'admin'", ai_js)
        self.assertIn("permissions = get_user_permissions(username)", ask_py)
        self.assertIn("if not is_admin:", ask_py)
        self.assertIn("fab.classList.remove('hidden');", ai_js)
        self.assertIn("dialog.classList.add('hidden-dialog');", ai_js)

    def test_dashboard_loads_split_page_scripts_without_large_inline_logic(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        expected_scripts = [
            "/static/js/auth.js",
            "/static/js/api.js",
            "/static/js/dashboard-shell.js",
            "/static/js/filter-components.js",
            "/static/js/dashboard.js",
            "/static/js/dashboard-utils.js",
            "/static/js/dashboard-filters.js",
            "/static/js/dashboard-sorting.js",
            "/static/js/dashboard-holdings.js",
        ]
        positions = []
        for script in expected_scripts:
            marker = f'<script src="{script}"></script>'
            self.assertIn(marker, html)
            positions.append(html.index(marker))
        self.assertEqual(positions, sorted(positions))

        inline_scripts = self.extract_inline_scripts(html)
        self.assertGreaterEqual(len(inline_scripts), 1)
        self.assertLess(max(len(script) for script in inline_scripts), 2000)

    def test_dashboard_page_scripts_stay_small_enough_to_review(self):
        max_bytes = 70 * 1024
        for script_path in DASHBOARD_SCRIPT_FILES:
            self.assertLess(
                script_path.stat().st_size,
                max_bytes,
                f"{script_path.name} should stay below {max_bytes} bytes",
            )

    def test_dashboard_initializes_via_initHoldingsPage(self):
        js = self.read_dashboard_logic()

        self.assertIn("function initHoldingsPage()", js)
        # The inline script in holdings.html calls initHoldingsPage directly
        self.assertIn("initHoldingsPage();", DASHBOARD_HTML.read_text(encoding="utf-8"))

    # ---------------------- Detail / transactions page tests ----------------------

    def test_detail_query_filters_are_rendered(self):
        html = TRANSACTIONS_HTML.read_text(encoding="utf-8")

        expected_filters = [
            ("账户", "detailAccountFilter"),
            ("持有人", "detailHolderFilter"),
            ("投资类型", "detailPortfolioTypeFilter"),
            ("投资子类型", "detailPortfolioSubtypeFilter"),
        ]
        for label, element_id in expected_filters:
            self.assertIn(label, html)
            self.assertIn(f'id="{element_id}"', html)

        expected_button_ids = [
            "detailSearchBtn",
            "detailResetBtn",
        ]
        for element_id in expected_button_ids:
            self.assertIn(f'id="{element_id}"', html)

        # Keyword filter replaces separate code/name filters
        self.assertIn('id="detailKeywordFilter"', html)
        self.assertIn('id="detailKeywordList"', html)
        self.assertIn('id="detailRmbBtn"', html)
        self.assertIn('id="detailLocalCurrencyBtn"', html)

    def test_detail_query_table_contains_date_and_clear_count_columns(self):
        html = TRANSACTIONS_HTML.read_text(encoding="utf-8")

        self.assertIn('id="detailDataTableBody"', html)
        expected_fields = [
            "日期",
            "账户",
            "持有人",
            "名称",
            "数量",
            "净值",
            "计算净值",
            "投资类型",
            "投资子类型",
            "清仓次数",
            "年化收益率",
            "累计收益",
            "日收益",
            "计算金额",
            "币种",
        ]
        actual_fields = []
        search_from = 0
        marker_prefix = 'data-field="'
        while True:
            marker_start = html.find(marker_prefix, search_from)
            if marker_start == -1:
                break
            value_start = marker_start + len(marker_prefix)
            value_end = html.find('"', value_start)
            actual_fields.append(html[value_start:value_end])
            search_from = value_end + 1
        self.assertEqual(actual_fields, expected_fields)

    def test_detail_query_uses_dedicated_api_endpoints(self):
        js = self.read_detail_logic()

        filter_options_call = "fetchWithErrorHandling('/api/detail-filter-options'"
        detail_data_call = "fetchWithErrorHandling('/api/detail-data'"
        self.assertIn(filter_options_call, js)
        self.assertIn(detail_data_call, js)

        detail_data_function = self.extract_function_containing(js, detail_data_call)
        self.assertNotIn("fetchWithErrorHandling('/api/data'", detail_data_function)

    def test_detail_query_uses_keyword_filtering(self):
        js = self.read_detail_logic()

        self.assertIn("detailKeywordFilter", js)
        self.assertIn("const keywordValue = detailKeywordFilter?.value.trim() || '';", js)
        self.assertIn("if (keywordValue) {", js)
        self.assertIn("filters.keyword = keywordValue;", js)

    def test_detail_query_sends_pagination_and_server_sort_parameters(self):
        detail_js = self.read_detail_logic()

        self.assertIn("const DETAIL_DEFAULT_PAGE_SIZE = 100;", detail_js)
        self.assertIn("let detailCurrentPage = 1;", detail_js)
        self.assertIn("let detailTotalPages = 0;", detail_js)
        self.assertIn("filters.page = detailCurrentPage;", detail_js)
        self.assertIn("filters.pageSize = detailPageSize;", detail_js)
        self.assertIn("filters.sortField = detailCurrentSortRule.field;", detail_js)
        self.assertIn("filters.sortDirection = detailCurrentSortRule.direction;", detail_js)

    def test_detail_query_currency_buttons_update_own_currency_and_reload_results(self):
        js = self.read_detail_logic()
        filter_function = self.extract_function_containing(js, "const filters = {")
        setup_start = js.index("function setupDetailEventListeners()")
        setup_end = js.index("function getDetailFilterValues()", setup_start)
        setup_function = js[setup_start:setup_end]

        self.assertIn("let detailCurrentCurrency = '人民币';", js)
        self.assertIn("currency: detailCurrentCurrency", filter_function)
        self.assertIn("const detailRmbBtn = document.getElementById('detailRmbBtn');", setup_function)
        self.assertIn("const detailLocalCurrencyBtn = document.getElementById('detailLocalCurrencyBtn');", setup_function)
        self.assertIn("updateDetailCurrencyButtonStyle('人民币');", setup_function)
        self.assertIn("detailCurrentCurrency = '人民币';", setup_function)
        self.assertIn("await refreshDetailFilterOptions();", setup_function)
        self.assertIn("await searchDetailData();", setup_function)
        self.assertIn("updateDetailCurrencyButtonStyle('本币');", setup_function)
        self.assertIn("detailCurrentCurrency = '本币';", setup_function)
        self.assertNotIn("currency: '人民币'", filter_function)

    def test_detail_query_table_keeps_header_fixed_during_vertical_scroll(self):
        html = TRANSACTIONS_HTML.read_text(encoding="utf-8")
        css = SHARED_CSS.read_text(encoding="utf-8")

        self.assertIn('class="detail-table-container"', html)
        self.assertIn(".detail-table-container {", css)
        self.assertIn("max-height: 600px;", css)
        self.assertIn("overflow-y: auto;", css)
        self.assertIn("overflow-x: auto;", css)
        self.assertIn(".detail-table-container thead th {", css)
        self.assertIn("position: sticky;", css)
        self.assertIn("top: 0;", css)
        self.assertIn("z-index: 10;", css)
        self.assertIn("background-color: #f9fafb;", css)

    def test_detail_query_renders_pagination_controls(self):
        html = TRANSACTIONS_HTML.read_text(encoding="utf-8")
        detail_js = self.read_detail_logic()

        self.assertIn('id="detailPrevPageBtn"', html)
        self.assertIn('id="detailNextPageBtn"', html)
        self.assertIn('id="detailPageInfo"', html)
        self.assertIn("function updateDetailPagination(pagination)", detail_js)
        self.assertIn("detailPrevPageBtn?.addEventListener('click'", detail_js)
        self.assertIn("detailNextPageBtn?.addEventListener('click'", detail_js)

    def test_detail_header_sort_requests_server_page(self):
        js = self.read_detail_logic()

        self.assertIn("async function sortAndDisplayDetailData()", js)
        self.assertIn("detailCurrentPage = 1;", js)
        self.assertIn("await searchDetailData();", js)
        self.assertNotIn("detailCurrentFilteredData = applyDetailSorting(detailCurrentFilteredData);", js)

    # ---------------------- Cross-page navigation tests ----------------------

    def test_reports_page_links_to_pages(self):
        reports_html = (PROJECT_ROOT / "frontend" / "analytics.html").read_text(encoding="utf-8")

        self.assertIn('href="/holdings.html"', reports_html)
        self.assertIn('href="/positions.html"', reports_html)
        self.assertIn('href="/transactions.html"', reports_html)
        self.assertIn('href="/analytics.html"', reports_html)
        self.assertNotIn(">投资明细<", reports_html)

    def test_admin_page_links_to_pages(self):
        admin_html = (PROJECT_ROOT / "frontend" / "admin.html").read_text(encoding="utf-8")

        self.assertIn('href="/holdings.html"', admin_html)
        self.assertIn('href="/positions.html"', admin_html)
        self.assertIn('href="/transactions.html"', admin_html)
        self.assertIn('href="/analytics.html"', admin_html)
        self.assertNotIn(">投资明细<", admin_html)
