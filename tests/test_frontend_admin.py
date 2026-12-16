"""Static checks for the admin frontend."""

import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ADMIN_HTML = PROJECT_ROOT / "frontend" / "admin.html"
ADMIN_TRADES_HTML = PROJECT_ROOT / "frontend" / "admin-trades.html"
ADMIN_SCRIPT_FILES = [
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-shared.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-users.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-bindings.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-trades.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-asset-codes.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-scripts.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-data-check.js",
    PROJECT_ROOT / "frontend" / "static" / "js" / "admin-init.js",
]
API_JS = PROJECT_ROOT / "frontend" / "static" / "js" / "api.js"


class TestAdminFrontend(unittest.TestCase):
    def read_admin_logic(self):
        return "\n".join(path.read_text(encoding="utf-8") for path in ADMIN_SCRIPT_FILES)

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

    def test_user_delete_checks_account_ratio_bindings_before_confirm(self):
        js = self.read_admin_logic()

        self.assertIn("async function confirmDeleteUser(username)", js)
        self.assertIn("await getBindings('', '', username)", js)
        self.assertIn("该用户已用于账户比例计算", js)
        # getBindings is called before the modal is shown in confirmDeleteUser
        # deleteTarget = username appears right before showDeleteConfirm in the user workflow
        self.assertLess(
            js.index("await getBindings('', '', username)"),
            js.index("deleteTarget = username;"),
        )

    def test_admin_api_helper_filters_bindings_by_username(self):
        js = API_JS.read_text(encoding="utf-8")

        self.assertIn("async function getBindings(account = '', holder = '', username = '')", js)
        self.assertIn("if (username) params.append('username', username);", js)

    def test_trade_and_asset_code_tables_have_copy_actions_before_edit_delete(self):
        js = self.read_admin_logic()

        trade_actions = js[js.index('<button class="trade-copy-btn'):js.index('</td>', js.index('<button class="trade-copy-btn'))]
        self.assertIn('>复制</button>', trade_actions)
        self.assertLess(trade_actions.index('trade-copy-btn'), trade_actions.index('trade-edit-btn'))
        self.assertLess(trade_actions.index('trade-edit-btn'), trade_actions.index('trade-delete-btn'))
        self.assertIn("showTradeModal('copy', res.data)", js)

        asset_code_actions = js[js.index("'<button class=\"ac-copy-btn"):js.index("'</td>';", js.index("'<button class=\"ac-copy-btn"))]
        self.assertIn('>复制</button>', asset_code_actions)
        self.assertLess(asset_code_actions.index('ac-copy-btn'), asset_code_actions.index('ac-edit-btn'))
        self.assertLess(asset_code_actions.index('ac-edit-btn'), asset_code_actions.index('ac-delete-btn'))
        self.assertIn('openAssetCodeCopyFromList(res.data)', js)

    def test_copy_modes_prefill_forms_without_edit_mode(self):
        js = self.read_admin_logic()

        self.assertIn("const isCopy = mode === 'copy';", js)
        self.assertIn("document.getElementById('tradeModalTitle').textContent = isEdit ? '编辑交易记录' : (isCopy ? '复制交易记录' : '新增交易记录');", js)
        self.assertIn("document.getElementById('editTradeId').value = isEdit ? tradeData.id : '';", js)
        self.assertIn("function openAssetCodeCopyFromList(data)", js)
        self.assertIn("document.getElementById('assetCodeModalTitle').textContent = '复制资产代码映射';", js)
        self.assertIn("document.getElementById('assetCodeEditMode').value = '';", js)

    def test_trade_amount_warning_removed_and_fee_zero_focus_selects_value(self):
        html = ADMIN_HTML.read_text(encoding="utf-8")
        js = self.read_admin_logic()

        self.assertNotIn('id="tradeAmountWarning"', html)
        self.assertNotIn('金额与（数量 x 价格）不一致', html)
        self.assertNotIn("warningEl.classList.remove('hidden')", js)
        self.assertIn("function selectZeroFeeValue()", js)
        self.assertIn("if (parseFloat(this.value) === 0) this.select();", js)
        self.assertIn("document.getElementById('tradeFee').addEventListener('focus', selectZeroFeeValue);", js)
        self.assertIn("document.getElementById('tradeFee').addEventListener('click', selectZeroFeeValue);", js)

    def test_non_cash_trade_submit_uses_calculated_amount(self):
        js = self.read_admin_logic()

        self.assertIn("const calculatedAmount = parseFloat((quantity * price).toFixed(2));", js)
        self.assertIn("amount: operation === '现金分红' ? amount : calculatedAmount,", js)
        self.assertNotIn("amount: operation === '现金分红' ? amount : (amount || quantity * price),", js)

    def test_trade_filter_has_name_between_code_and_operation(self):
        html = ADMIN_TRADES_HTML.read_text(encoding="utf-8")

        account_index = html.index('id="filterAccount"')
        holder_index = html.index('id="filterHolder"')
        keyword_index = html.index('id="filterKeyword"')
        operation_index = html.index('id="filterOperation"')
        self.assertLess(account_index, holder_index)
        self.assertLess(holder_index, keyword_index)
        self.assertLess(keyword_index, operation_index)
        self.assertIn('list="tradeKeywordList"', html)

    def test_account_holder_code_name_inputs_use_datalists(self):
        html = ADMIN_TRADES_HTML.read_text(encoding="utf-8")

        expected_inputs = [
            ('id="filterAccount"', 'list="tradeAccountList"'),
            ('id="filterHolder"', 'list="tradeHolderList"'),
            ('id="tradeAccount"', 'list="tradeAccountList"'),
            ('id="tradeHolder"', 'list="tradeHolderList"'),
            ('id="tradeCode"', 'list="tradeCodeList"'),
            ('id="tradeName"', 'list="tradeNameList"'),
        ]
        for element_marker, list_marker in expected_inputs:
            element_index = html.index(element_marker)
            element_end = html.index('>', element_index)
            self.assertIn(list_marker, html[element_index:element_end])

        self.assertIn('<datalist id="tradeAccountList">', html)
        self.assertIn('<datalist id="tradeHolderList">', html)
        self.assertIn('<datalist id="tradeCodeList">', html)
        self.assertIn('<datalist id="tradeNameList">', html)

        trade_name_index = html.index('id="tradeName"')
        trade_name_end = html.index('>', trade_name_index)
        self.assertNotIn('readonly', html[trade_name_index:trade_name_end])

    def test_admin_api_helper_loads_trade_options_and_posts_default_trades(self):
        js = API_JS.read_text(encoding="utf-8")

        self.assertIn("async function getTradeOptions()", js)
        self.assertIn("apiGet('/api/admin/trade-options')", js)
        self.assertIn("async function getDefaultTrades(filterData = {})", js)
        self.assertIn("apiPost('/api/admin/trades-default', filterData)", js)

    def test_admin_page_uses_default_trades_on_initial_load_and_reset(self):
        js = self.read_admin_logic()

        self.assertIn("let useDefaultTrades = true;", js)
        self.assertIn("getDefaultTrades({ limit: tradePageSize, offset: currentTradePage * tradePageSize });", js)
        self.assertNotIn("const defaultTradesRequest = getDefaultTrades", js)
        self.assertIn("useDefaultTrades = false;", js)
        self.assertIn("useDefaultTrades = true;", js)

    def test_admin_page_has_code_name_locking_for_filters_and_form(self):
        js = self.read_admin_logic()

        # The filter now uses keyword search; only the trade form has code-name locking
        self.assertIn("setupCodeNameBinding('tradeCode', 'tradeName', 'tradeCurrency')", js)
        self.assertIn("nameInput.disabled = true", js)
        self.assertIn("codeInput.disabled = true", js)
        self.assertIn("nameInput.disabled = false", js)
        self.assertIn("codeInput.disabled = false", js)
        self.assertIn("uniqueCodes.length === 1", js)
        self.assertIn("nameInput.value = '';", js)
        self.assertIn("codeInput.value = '';", js)

        code_unresolved_branch = """        } else {
            nameInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
        }"""
        name_unresolved_branch = """        } else {
            codeInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
        }"""
        self.assertIn(code_unresolved_branch, js)
        self.assertIn(name_unresolved_branch, js)

    def test_admin_dates_remain_yyyy_mm_dd_inputs_and_displays(self):
        html = ADMIN_TRADES_HTML.read_text(encoding="utf-8")
        js = self.read_admin_logic()

        self.assertIn('type="text" id="filterStartDate"', html)
        self.assertIn('type="text" id="filterEndDate"', html)
        self.assertIn('type="text" id="tradeDate"', html)
        self.assertIn('class="date-input w-full"', html)
        self.assertIn("formatDateForInput(t.日期)", js)

    def test_trade_table_uses_no_scroll_compact_layout(self):
        html = ADMIN_TRADES_HTML.read_text(encoding="utf-8")
        js = self.read_admin_logic()

        self.assertIn('id="tradeTableContainer" class="overflow-hidden relative"', html)
        self.assertIn('class="w-full table-auto divide-y divide-gray-200 text-[13px]"', html)
        self.assertNotIn('id="tradeTableContainer" class="overflow-x-auto"', html)
        self.assertIn('class="hidden" data-trade-col="id"', html)
        self.assertIn('class="w-[8%] px-2 py-2 text-center text-xs font-medium text-gray-500 uppercase whitespace-nowrap"', html)
        self.assertIn('class="w-[4%] px-2 py-2 text-center text-xs font-medium text-gray-500 uppercase whitespace-nowrap sortable-header" data-sort="操作">操作 <span class="sort-indicator"></span></th>', html)
        self.assertIn('class="w-[10%] px-2 py-2 text-center text-xs font-medium text-gray-500 uppercase whitespace-nowrap">管理</th>', html)
        self.assertIn('<td class="hidden" data-trade-col="id">${t.id || \'\'}</td>', js)
        self.assertIn('class="px-2 py-2 text-[13px] text-gray-700 truncate"', js)
        self.assertIn('<td class="px-2 py-2 text-[13px] text-center whitespace-nowrap">', js)
        self.assertNotIn('<td class="px-2 py-2 text-[13px] text-center whitespace-nowrap truncate">', js)

    def test_sync_all_consumes_completed_child_events_immediately(self):
        js = self.read_admin_logic()

        self.assertIn("function refreshCompletedScriptStatus(allStatus)", js)
        self.assertIn("var completedScriptId = allStatus.completed_script_id;", js)
        self.assertIn("if (completedScriptId === 'market_calendar')", js)
        self.assertIn("refreshCompletedScriptStatus(allStatus);", js)
        self.assertLess(
            js.index("refreshCompletedScriptStatus(allStatus);"),
            js.index("if (allStatus.status === 'running')"),
        )

    def test_sync_all_polling_does_not_stop_just_because_sse_opened(self):
        js = self.read_admin_logic()

        self.assertNotIn("if (syncAllSseActive) return; // SSE 正常，跳过轮询", js)
        self.assertIn("var syncAllLastSseMessageAt = 0;", js)
        self.assertIn("function isSyncAllSseFresh()", js)
        self.assertIn("syncAllLastSseMessageAt = Date.now();", js)
        self.assertIn("if (isSyncAllSseFresh())", js)

    def test_admin_loads_split_page_scripts_after_shared_api_without_large_inline_logic(self):
        html = ADMIN_HTML.read_text(encoding="utf-8")

        expected_scripts = [
            "/static/js/api.js",
            "/static/js/admin-shared.js",
            "/static/js/admin.js",
            "/static/js/admin-scripts.js",
            "/static/js/admin-data-check.js",
            "/static/js/admin-init.js",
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

    def test_admin_page_scripts_stay_small_enough_to_review(self):
        max_bytes = 70 * 1024
        for script_path in ADMIN_SCRIPT_FILES:
            self.assertLess(
                script_path.stat().st_size,
                max_bytes,
                f"{script_path.name} should stay below {max_bytes} bytes",
            )
