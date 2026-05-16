"""Static checks for the dashboard frontend."""

import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_HTML = PROJECT_ROOT / "frontend" / "dashboard.html"
DASHBOARD_TABLES_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "tables.js"
SHARED_CSS = PROJECT_ROOT / "frontend" / "static" / "css" / "shared.css"


class TestDashboardFrontend(unittest.TestCase):
    def extract_detail_query_page(self, html):
        start_marker = 'id="detail-query-page"'
        try:
            marker_index = html.index(start_marker)
        except ValueError:
            self.fail('Expected dashboard.html to contain a detail query page with id="detail-query-page"')

        page_start = html.rfind("<", 0, marker_index)
        if page_start == -1:
            page_start = marker_index

        end_candidates = []
        loading_index = html.find('id="detailLoadingState"', marker_index)
        if loading_index != -1:
            end_candidates.append(html.rfind("<", 0, loading_index))

        next_page_index = html.find('-page"', marker_index + len(start_marker))
        if next_page_index != -1:
            next_tag_start = html.rfind("<", 0, next_page_index)
            if next_tag_start != -1:
                end_candidates.append(next_tag_start)

        valid_end_candidates = [index for index in end_candidates if index > page_start]
        page_end = min(valid_end_candidates) if valid_end_candidates else len(html)
        return html[page_start:page_end]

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

    def test_detail_table_heading_uses_holding_detail_copy(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("持仓明细数据", html)
        self.assertNotIn("投资明细数据", html)

    def test_dashboard_defaults_to_daily_profit_descending_sort(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("const DEFAULT_SORT_RULE = { field: '日收益', direction: 'desc' };", html)
        self.assertIn("let currentSortRule = getDefaultSortRule();", html)

    def test_clicking_headers_replaces_sort_field_and_starts_descending(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("function updateSortRuleForField(field)", html)
        self.assertIn("currentSortRule = { field, direction: 'desc' };", html)
        self.assertIn("currentSortRule.direction = currentSortRule.direction === 'desc' ? 'asc' : 'desc';", html)
        self.assertNotIn("currentSortRules.push", html)

    def test_sort_indicators_show_only_active_direction(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("indicator.textContent = currentSortRule.direction === 'asc' ? '↑' : '↓';", html)
        self.assertNotIn("${index + 1}", html)

    def test_detail_table_header_is_sticky(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("position: sticky;", html)
        self.assertIn("top: 0;", html)

    def test_search_results_are_sorted_before_table_rendering(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("currentFilteredData = applyCurrentSorting(filteredData);", html)
        self.assertIn("updateTable(currentFilteredData);", html)

    def test_tables_module_uses_same_single_column_sorting(self):
        js = DASHBOARD_TABLES_JS.read_text(encoding="utf-8")

        self.assertIn("let currentSortRule =", js)
        self.assertIn("function updateSortRuleForField(field)", js)
        self.assertIn("currentSortRule = { field, direction: 'desc' };", js)
        self.assertIn("indicator.textContent = currentSortRule.direction === 'asc' ? '↑' : '↓';", js)
        self.assertNotIn("currentSortRules.push", js)

    def test_date_picker_preserves_current_currency_when_refreshing_filters(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("getFiltersByDate(dateStr, '', window.currentCurrency);", html)
        self.assertNotIn("getFiltersByDate(dateStr);", html)

    def test_shared_api_filter_helper_accepts_currency(self):
        js = (PROJECT_ROOT / "frontend" / "static" / "js" / "api.js").read_text(encoding="utf-8")

        self.assertIn("async function getFiltersByDate(date, portfolioType = '', currency = '')", js)
        self.assertIn("const requestBody = { date, portfolioType };", js)
        self.assertIn("requestBody.currency = currency;", js)

    def test_currency_switch_preserves_existing_detail_filters(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        reload_start = html.index("async function reloadDataWithCurrency()")
        reload_end = html.index("function initializeDatePicker", reload_start)
        reload_function = html[reload_start:reload_end]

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

    def test_dashboard_navigation_has_holding_and_detail_query_pages(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("持仓查询", html)
        self.assertIn("明细查询", html)
        self.assertIn('data-page="holding-query"', html)
        self.assertIn('data-page="detail-query"', html)
        self.assertNotIn(">投资明细<", html)

    def test_detail_query_filters_are_rendered(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        detail_page = self.extract_detail_query_page(html)

        expected_filters = [
            ("账户", "detailAccountFilter"),
            ("持有人", "detailHolderFilter"),
            ("投资类型", "detailPortfolioTypeFilter"),
            ("投资子类型", "detailPortfolioSubtypeFilter"),
            ("代码", "detailCodeFilter"),
            ("名称", "detailNameFilter"),
        ]
        for label, element_id in expected_filters:
            self.assertIn(label, detail_page)
            self.assertIn(f'id="{element_id}"', detail_page)

        expected_button_ids = [
            "detailSearchBtn",
            "detailResetBtn",
            "detailRmbBtn",
            "detailLocalCurrencyBtn",
        ]
        for element_id in expected_button_ids:
            self.assertIn(f'id="{element_id}"', detail_page)

    def test_detail_query_table_contains_date_and_clear_count_columns(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        detail_page = self.extract_detail_query_page(html)

        self.assertIn('id="detailDataTableBody"', detail_page)
        expected_fields = [
            "日期",
            "账户",
            "持有人",
            "代码",
            "名称",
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
            marker_start = detail_page.find(marker_prefix, search_from)
            if marker_start == -1:
                break
            value_start = marker_start + len(marker_prefix)
            value_end = detail_page.find('"', value_start)
            actual_fields.append(detail_page[value_start:value_end])
            search_from = value_end + 1
        self.assertEqual(actual_fields, expected_fields)

    def test_detail_query_uses_dedicated_api_endpoints(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        filter_options_call = "fetchWithErrorHandling('/api/detail-filter-options'"
        detail_data_call = "fetchWithErrorHandling('/api/detail-data'"
        self.assertIn(filter_options_call, html)
        self.assertIn(detail_data_call, html)

        detail_data_function = self.extract_function_containing(html, detail_data_call)
        self.assertNotIn("fetchWithErrorHandling('/api/data'", detail_data_function)

    def test_detail_query_has_code_name_locking_logic(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        detail_code_block = self.extract_function_containing(html, "detailCodeFilter")
        detail_name_block = self.extract_function_containing(html, "detailNameFilter")
        self.assertIn("detailNameFilter.disabled = true", html)
        self.assertIn("detailCodeFilter.disabled = true", html)
        self.assertIn("detailNameFilter.disabled = false", html)
        self.assertIn("detailCodeFilter.disabled = false", html)
        self.assertIn("detailCodeFilter.addEventListener('change'", html)
        self.assertIn("detailNameFilter.addEventListener('change'", html)
        self.assertIn("detailCodeFilter.addEventListener('input'", html)
        self.assertIn("detailNameFilter.addEventListener('input'", html)
        self.assertIn("detailNameFilter.value = pair.name", detail_code_block)
        self.assertIn("detailCodeFilter.value = uniqueCodes[0]", detail_name_block)
        self.assertIn("detailCodeFilter.value = ''", html)
        self.assertIn("detailNameFilter.value = ''", html)

    def test_detail_query_sends_pagination_and_server_sort_parameters(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("const DETAIL_DEFAULT_PAGE_SIZE = 100;", html)
        self.assertIn("let detailCurrentPage = 1;", html)
        self.assertIn("let detailTotalPages = 0;", html)
        self.assertIn("filters.page = detailCurrentPage;", html)
        self.assertIn("filters.pageSize = DETAIL_DEFAULT_PAGE_SIZE;", html)
        self.assertIn("filters.sortField = detailCurrentSortRule.field;", html)
        self.assertIn("filters.sortDirection = detailCurrentSortRule.direction;", html)

    def test_detail_query_renders_pagination_controls(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn('id="detailPrevPageBtn"', html)
        self.assertIn('id="detailNextPageBtn"', html)
        self.assertIn('id="detailPageInfo"', html)
        self.assertIn("function updateDetailPagination(pagination)", html)
        self.assertIn("detailPrevPageBtn?.addEventListener('click'", html)
        self.assertIn("detailNextPageBtn?.addEventListener('click'", html)

    def test_detail_header_sort_requests_server_page(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("async function sortAndDisplayDetailData()", html)
        self.assertIn("detailCurrentPage = 1;", html)
        self.assertIn("await searchDetailData();", html)
        self.assertNotIn("detailCurrentFilteredData = applyDetailSorting(detailCurrentFilteredData);", html)

    def test_enter_key_routes_to_visible_query_page(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("document.getElementById('detail-query-page')", html)
        self.assertIn("searchDetailData();", html)
        self.assertIn("searchData();", html)

    def test_local_api_base_uses_window_origin(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")
        self.assertIn("window.location.origin", html)
        self.assertNotIn("apiBaseUrl = 'http://localhost:8000'", html)

    def test_shared_api_helper_uses_window_origin_locally(self):
        api_js = (PROJECT_ROOT / "frontend" / "static" / "js" / "api.js").read_text(encoding="utf-8")
        self.assertIn("window.location.origin", api_js)
        self.assertNotIn("apiBaseUrl = 'http://localhost:8000'", api_js)
