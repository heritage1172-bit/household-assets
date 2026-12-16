// ==================== 资金流水管理 ====================

var cfCurrentPage = 0;
var cfPageSize = 20;
var cfTotal = 0;
var cfSortField = '日期';
var cfSortOrder = 'desc';
var cfDeleteTarget = null;

// ---------------------- 工具函数 ----------------------

function formatAmount(num) {
    var n = Number(num);
    if (isNaN(n)) return '0.00';
    return n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatInt(num) {
    var n = Number(num);
    if (isNaN(n)) return '0';
    return Math.round(n).toLocaleString('en-US');
}

// ---------------------- 资产账户数据 ----------------------

var cfAccountHolderPairs = []; // [{账户, 持有人}, ...]
var cfAccounts = [];           // unique accounts
var cfHolders = [];            // unique holders

async function loadCapitalFlowOptions() {
    try {
        var res = await getAssetAccountOptions();
        if (res.success && res.data) {
            cfAccountHolderPairs = res.data;
            cfAccounts = uniqueSorted(res.data.map(function(r) { return r['账户']; }));
            cfHolders = uniqueSorted(res.data.map(function(r) { return r['持有人']; }));
        }
    } catch (e) {
        console.error('加载资产账户选项失败:', e);
    }
    refreshCfSelects(null, null);
}

function uniqueSorted(arr) {
    var seen = {};
    var result = [];
    for (var i = 0; i < arr.length; i++) {
        if (!seen[arr[i]]) { seen[arr[i]] = true; result.push(arr[i]); }
    }
    result.sort();
    return result;
}

function getHoldersForAccount(account) {
    return uniqueSorted(cfAccountHolderPairs
        .filter(function(r) { return r['账户'] === account; })
        .map(function(r) { return r['持有人']; }));
}

function getAccountsForHolder(holder) {
    return uniqueSorted(cfAccountHolderPairs
        .filter(function(r) { return r['持有人'] === holder; })
        .map(function(r) { return r['账户']; }));
}

function fillSelectOptions(selectId, items, placeholder) {
    var select = document.getElementById(selectId);
    if (!select) return;
    var currentVal = select.value;
    select.innerHTML = '<option value="">' + (placeholder || '全部') + '</option>';
    items.forEach(function(item) {
        var opt = document.createElement('option');
        opt.value = item;
        opt.textContent = item;
        select.appendChild(opt);
    });
    select.value = currentVal;
    // If current value not in new options, clear it
    if (select.value !== currentVal) select.value = '';
}

function refreshCfSelects(lockedAccount, lockedHolder) {
    // Filter: always show all
    fillSelectOptions('cfFilterAccount', cfAccounts, '全部');
    fillSelectOptions('cfFilterHolder', cfHolders, '全部');

    // Form: cross-filter based on the other field
    var formAccounts = lockedHolder ? getAccountsForHolder(lockedHolder) : cfAccounts;
    var formHolders = lockedAccount ? getHoldersForAccount(lockedAccount) : cfHolders;

    fillSelectOptions('cfFormAccount', formAccounts, '请选择账户');
    fillSelectOptions('cfFormHolder', formHolders, '请选择持有人');

    // If locked value is set, restore it (fillSelectOptions may have cleared a valid value)
    if (lockedAccount) document.getElementById('cfFormAccount').value = lockedAccount;
    if (lockedHolder) document.getElementById('cfFormHolder').value = lockedHolder;
}

function autoFillCfPartner(changedField) {
    if (changedField === 'account') {
        var account = document.getElementById('cfFormAccount').value;
        if (!account) {
            refreshCfSelects(null, null);
            return;
        }
        var holders = getHoldersForAccount(account);
        refreshCfSelects(account, null);
        if (holders.length === 1) {
            document.getElementById('cfFormHolder').value = holders[0];
        }
    } else if (changedField === 'holder') {
        var holder = document.getElementById('cfFormHolder').value;
        if (!holder) {
            refreshCfSelects(null, null);
            return;
        }
        var accounts = getAccountsForHolder(holder);
        refreshCfSelects(null, holder);
        if (accounts.length === 1) {
            document.getElementById('cfFormAccount').value = accounts[0];
        }
    }
}

// ---------------------- 列表加载 ----------------------

async function loadCapitalFlowList() {
    var overlay = document.getElementById('cfLoadingOverlay');
    if (overlay) overlay.classList.remove('hidden');

    var filters = {
        account: (document.getElementById('cfFilterAccount').value || '').trim() || undefined,
        holder: (document.getElementById('cfFilterHolder').value || '').trim() || undefined,
        flow_type: document.getElementById('cfFilterType').value || undefined,
        start_date: document.getElementById('cfFilterDateStart').value || undefined,
        end_date: document.getElementById('cfFilterDateEnd').value || undefined,
        page: cfCurrentPage,
        page_size: cfPageSize,
        sort_field: cfSortField || undefined,
        sort_order: cfSortOrder || undefined
    };

    try {
        var res = await getCapitalFlows(filters);
        if (res.success) {
            cfTotal = res.total || 0;
            renderCapitalFlowTable(res.data || []);
        } else {
            throw new Error(res.message || '查询失败');
        }
    } catch (e) {
        document.getElementById('cfTableBody').innerHTML = '';
        document.getElementById('cfEmptyState').classList.remove('hidden');
        updatePagination('cfPagination', cfCurrentPage, cfPageSize, 0);
        console.error('加载资金流水失败:', e);
    } finally {
        if (overlay) overlay.classList.add('hidden');
    }
}

// ---------------------- 表格渲染 ----------------------

function renderCapitalFlowTable(rows) {
    var tbody = document.getElementById('cfTableBody');
    tbody.innerHTML = '';

    if (!rows.length) {
        document.getElementById('cfEmptyState').classList.remove('hidden');
        updatePagination('cfPagination', cfCurrentPage, cfPageSize, 0);
        return;
    }
    document.getElementById('cfEmptyState').classList.add('hidden');

    // Clear sort indicators
    document.querySelectorAll('#cfTableContainer .sort-indicator').forEach(function(el) {
        el.classList.remove('desc', 'asc');
    });
    if (cfSortField) {
        var activeTh = document.querySelector('#cfTableContainer th[data-cf-sort="' + cfSortField + '"] .sort-indicator');
        if (activeTh) activeTh.classList.add(cfSortOrder);
    }

    rows.forEach(function(r) {
        var tr = document.createElement('tr');
        tr.className = 'hover:bg-gray-50 transition-colors';

        var dateRaw = r['日期'] || '';
        var dateStr = typeof dateRaw === 'string' ? dateRaw.slice(0, 10) : String(dateRaw).slice(0, 10);
        var amount = formatAmount(r['金额']);

        var isOutflow = r['类型'] === '资金取出';
        var isExchange = r['类型'] === '货币兑换';
        var amountClass = isExchange ? 'text-gray-700' : (isOutflow ? 'text-success' : 'text-danger');
        var amountPrefix = isOutflow ? '-' : '';

        var fee = formatAmount(r['手续费'] || 0);
        var feeStr = Number(r['手续费'] || 0) > 0 ? escapeHtml(fee) : '<span class="text-gray-400">-</span>';

        var amountCol, currencyCol;
        if (isExchange) {
            var srcCur = r['转出币种'] || '';
            var tgtCur = r['转入币种'] || '';
            var srcAmt = r['转出金额'] != null ? formatAmount(r['转出金额']) : amount;
            var tgtAmt = r['转入金额'] != null ? formatAmount(r['转入金额']) : '0.00';
            amountCol = '<span class="text-gray-600">' + escapeHtml(srcCur) + ' ' + escapeHtml(srcAmt) + '</span><br><span class="text-primary">→ ' + escapeHtml(tgtCur) + ' ' + escapeHtml(tgtAmt) + '</span>';
            currencyCol = escapeHtml(srcCur);
        } else {
            amountCol = amountPrefix + escapeHtml(amount);
            currencyCol = escapeHtml(r['币种'] || '');
        }

        tr.innerHTML =
            '<td class="px-2 py-2 text-[13px] text-gray-600 truncate" title="' + escapeHtml(dateStr) + '">' + escapeHtml(dateStr) + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-700 truncate" title="' + escapeHtml(r['账户'] || '') + '">' + escapeHtml(r['账户'] || '') + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-700 truncate" title="' + escapeHtml(r['持有人'] || '') + '">' + escapeHtml(r['持有人'] || '') + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-700 truncate" title="' + escapeHtml(r['类型'] || '') + '">' + escapeHtml(r['类型'] || '') + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-right font-mono truncate ' + amountClass + '" title="' + amountCol.replace(/<[^>]*>/g, '') + '">' + amountCol + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-600 truncate" title="' + escapeHtml(currencyCol) + '">' + currencyCol + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-right font-mono text-gray-600 truncate" title="' + escapeHtml(fee) + '">' + feeStr + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-500 truncate" title="' + escapeHtml(r['备注'] || '') + '">' + escapeHtml(r['备注'] || '') + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-center">' +
                '<button class="cf-copy-btn text-accent hover:underline mr-1" data-id="' + r.id + '">复制</button>' +
                '<button class="cf-edit-btn text-primary hover:underline mr-1" data-id="' + r.id + '">编辑</button>' +
                '<button class="cf-delete-btn text-danger hover:underline" data-id="' + r.id + '">删除</button>' +
            '</td>';
        tbody.appendChild(tr);
    });

    // Bind copy buttons
    tbody.querySelectorAll('.cf-copy-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            copyCfRecord(parseInt(btn.dataset.id));
        });
    });

    // Bind edit buttons
    tbody.querySelectorAll('.cf-edit-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            showCfModal('edit', parseInt(btn.dataset.id));
        });
    });

    // Bind delete buttons
    tbody.querySelectorAll('.cf-delete-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            showCfDeleteConfirm(parseInt(btn.dataset.id));
        });
    });

    // Pagination
    updatePagination('cfPagination', cfCurrentPage, cfPageSize, cfTotal);
}

// ---------------------- Modal ----------------------

function showCfModal(mode, editId) {
    var form = document.getElementById('cfForm');
    form.reset();
    document.getElementById('cfEditId').value = '';
    document.getElementById('cfFormError').classList.add('hidden');

    // Reset cross-filter state
    refreshCfSelects(null, null);

    if (mode === 'add') {
        document.getElementById('cfModalTitle').textContent = '新增资金流水';
    } else if (mode === 'edit' && editId) {
        document.getElementById('cfModalTitle').textContent = '编辑资金流水';
        document.getElementById('cfEditId').value = editId;
        populateCfForm(editId);
    }

    document.getElementById('cfModal').classList.remove('hidden');

    // 在 modal 显示后初始化 flatpickr，确保元素可见时再挂载
    var dateEl = document.getElementById('cfFormDate');
    if (dateEl) {
        if (dateEl._flatpickr) dateEl._flatpickr.destroy();
        createDatePicker(dateEl, { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });
    }
}

function hideCfModal() {
    document.getElementById('cfModal').classList.add('hidden');
}

async function populateCfForm(id) {
    try {
        var response = await apiGet('/api/admin/capital-flows/' + id);
        var result = await parseResponse(response);
        if (result.success && result.data) {
            fillCfFormFields(result.data);
        }
    } catch (e) {
        console.error('获取资金流水详情失败:', e);
    }
}

function fillCfFormFields(d) {
    document.getElementById('cfFormDate').value = typeof d['日期'] === 'string' ? d['日期'].slice(0, 10) : '';
    document.getElementById('cfFormType').value = d['类型'] || '';
    document.getElementById('cfFormAmount').value = d['金额'] || '';
    document.getElementById('cfFormCurrency').value = d['币种'] || '人民币';
    document.getElementById('cfFormFee').value = d['手续费'] != null ? d['手续费'] : '0';
    document.getElementById('cfFormRemark').value = d['备注'] || '';
    document.getElementById('cfFormSourceCurrency').value = d['转出币种'] || '';
    document.getElementById('cfFormTargetCurrency').value = d['转入币种'] || '';
    document.getElementById('cfFormSourceAmount').value = d['转出金额'] != null ? d['转出金额'] : '';
    document.getElementById('cfFormTargetAmount').value = d['转入金额'] != null ? d['转入金额'] : '';

    // Toggle exchange fields visibility
    toggleExchangeFields(d['类型'] || '');

    // Set account and holder with cross-filtering: first account, then holder
    var account = d['账户'] || '';
    var holder = d['持有人'] || '';
    refreshCfSelects(null, null);
    document.getElementById('cfFormAccount').value = account;
    refreshCfSelects(account, null);
    document.getElementById('cfFormHolder').value = holder;
}

function toggleExchangeFields(flowType) {
    var exchangeFields = document.getElementById('cfExchangeFields');
    var amountCurrencyRow = document.getElementById('cfAmountCurrencyRow');
    var amountInput = document.getElementById('cfFormAmount');
    var currencySelect = document.getElementById('cfFormCurrency');
    var isExchange = flowType === '货币兑换';

    // Toggle exchange fields and amount/currency row
    if (exchangeFields) exchangeFields.classList.toggle('hidden', !isExchange);
    if (amountCurrencyRow) amountCurrencyRow.classList.toggle('hidden', isExchange);

    // Toggle required on amount (not required for exchange)
    if (amountInput) amountInput.required = !isExchange;
    if (currencySelect) currencySelect.required = !isExchange;

    // Update required on exchange fields
    var srcCurrency = document.getElementById('cfFormSourceCurrency');
    var tgtCurrency = document.getElementById('cfFormTargetCurrency');
    var srcAmount = document.getElementById('cfFormSourceAmount');
    var tgtAmount = document.getElementById('cfFormTargetAmount');
    if (srcCurrency) srcCurrency.required = isExchange;
    if (tgtCurrency) tgtCurrency.required = isExchange;
    if (srcAmount) srcAmount.required = isExchange;
    if (tgtAmount) tgtAmount.required = isExchange;
}

async function copyCfRecord(id) {
    try {
        var response = await apiGet('/api/admin/capital-flows/' + id);
        var result = await parseResponse(response);
        if (result.success && result.data) {
            showCfModal('add');
            fillCfFormFields(result.data);
        }
    } catch (e) {
        console.error('复制资金流水失败:', e);
    }
}

// ---------------------- 删除确认 ----------------------

function showCfDeleteConfirm(id) {
    cfDeleteTarget = id;
    showDeleteConfirm('确定要删除这条资金流水记录吗？', async function() {
        if (!cfDeleteTarget) return;
        try {
            var res = await deleteCapitalFlow(cfDeleteTarget);
            cfDeleteTarget = null;
            if (res.success) { loadCapitalFlowList(); loadCapitalFlowOptions(); loadAccountSummary(); }
            else { alert(res.message || '删除失败'); }
        } catch (e) { alert('删除失败: ' + e.message); }
    });
}

// ---------------------- 账户汇总 ----------------------

async function loadAccountSummary() {
    try {
        var res = await getAccountSummary();
        if (res.success && res.data) {
            renderAccountSummary(res.data);
        }
    } catch (e) {
        console.error('加载账户汇总失败:', e);
    }
}

function renderAccountSummary(rows) {
    var container = document.getElementById('cfAccountSummary');
    if (!rows.length) {
        if (container) container.classList.add('hidden');
        return;
    }
    if (container) container.classList.remove('hidden');

    // 按币种分组
    var currencyGroups = { '人民币': [], '美元': [], '港币': [] };
    rows.forEach(function(r) {
        var c = r['币种'] || '';
        if (currencyGroups[c]) {
            currencyGroups[c].push(r);
        } else {
            // 兜底：未知币种归入人民币
            currencyGroups['人民币'].push(r);
        }
    });

    // 渲染每个币种区块
    renderCurrencyBlock('CNY', currencyGroups['人民币']);
    renderCurrencyBlock('USD', currencyGroups['美元']);
    renderCurrencyBlock('HKD', currencyGroups['港币']);
}

function renderCurrencyBlock(currency, rows) {
    var block = document.getElementById('cfSummary' + currency);
    var tbody = document.getElementById('cfSummary' + currency + 'Body');
    if (!block || !tbody) return;

    if (!rows.length) {
        block.classList.add('hidden');
        return;
    }
    block.classList.remove('hidden');
    tbody.innerHTML = '';

    var totalIn = 0, totalOut = 0, totalAll = 0;

    rows.forEach(function(r) {
        var inp = r['资金转入'] || 0;
        var out = r['资金取出'] || 0;
        var sum = r['总金额'] || 0;
        totalIn += inp;
        totalOut += out;
        totalAll += sum;

        var tr = document.createElement('tr');
        tr.innerHTML =
            '<td class="px-2 py-1.5 text-gray-700 font-medium">' + escapeHtml(r['账户']) + '</td>' +
            '<td class="px-2 py-1.5 text-gray-600">' + escapeHtml(r['持有人']) + '</td>' +
            '<td class="px-2 py-1.5 text-right font-mono font-bold ' + (sum >= 0 ? 'text-primary' : 'text-danger') + '">' + formatInt(sum) + '</td>' +
            '<td class="px-2 py-1.5 text-right font-mono text-danger">' + formatInt(inp) + '</td>' +
            '<td class="px-2 py-1.5 text-right font-mono text-success">' + formatInt(out) + '</td>';
        tbody.appendChild(tr);
    });

    // 小计行
    var trTotal = document.createElement('tr');
    trTotal.className = 'bg-gray-100/70 font-bold';
    trTotal.innerHTML =
        '<td class="px-2 py-1.5 text-gray-700" colspan="2">小计</td>' +
        '<td class="px-2 py-1.5 text-right font-mono font-bold text-primary">' + formatInt(totalAll) + '</td>' +
        '<td class="px-2 py-1.5 text-right font-mono text-danger">' + formatInt(totalIn) + '</td>' +
        '<td class="px-2 py-1.5 text-right font-mono text-success">' + formatInt(totalOut) + '</td>';
    tbody.appendChild(trTotal);

    // 标题栏总金额
    var totalEl = document.getElementById('cfSummary' + currency + 'Total');
    if (totalEl) totalEl.textContent = formatInt(totalAll);
}

// ---------------------- 事件绑定 ----------------------

// ==================== 页面入口（独立页面模式） ====================
function initCapitalFlowsPage() {
    loadCapitalFlowOptions();
    loadCapitalFlowList();
    loadAccountSummary();

    // 统一的日期选择器（不限制交易日，支持手动输入）
    createDatePicker('#cfFilterDateStart', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });
    createDatePicker('#cfFilterDateEnd', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });

    document.getElementById('searchCapitalFlowBtn').addEventListener('click', function() {
        cfCurrentPage = 0;
        loadCapitalFlowList();
    });

    document.getElementById('resetCapitalFlowFilterBtn').addEventListener('click', function() {
        document.getElementById('cfFilterAccount').value = '';
        document.getElementById('cfFilterHolder').value = '';
        document.getElementById('cfFilterType').value = '';
        document.getElementById('cfFilterDateStart').value = '';
        document.getElementById('cfFilterDateEnd').value = '';
        cfCurrentPage = 0;
        loadCapitalFlowList();
    });

    document.getElementById('addCapitalFlowBtn').addEventListener('click', function() {
        showCfModal('add');
    });

    document.getElementById('cancelCfBtn').addEventListener('click', hideCfModal);

    document.getElementById('cfForm').addEventListener('submit', async function(e) {
        e.preventDefault();
        var errorEl = document.getElementById('cfFormError');
        errorEl.classList.add('hidden');

        var flowType = document.getElementById('cfFormType').value;
        var isExchange = flowType === '货币兑换';
        var payload = {
            '日期': document.getElementById('cfFormDate').value,
            '账户': document.getElementById('cfFormAccount').value.trim(),
            '持有人': document.getElementById('cfFormHolder').value.trim(),
            '类型': flowType,
            '金额': isExchange
                ? (parseFloat(document.getElementById('cfFormSourceAmount').value) || 0)
                : (parseFloat(document.getElementById('cfFormAmount').value) || 0),
            '币种': isExchange
                ? document.getElementById('cfFormSourceCurrency').value
                : document.getElementById('cfFormCurrency').value,
            '手续费': parseFloat(document.getElementById('cfFormFee').value) || 0,
            '备注': document.getElementById('cfFormRemark').value.trim() || null
        };

        if (isExchange) {
            payload['转出币种'] = document.getElementById('cfFormSourceCurrency').value;
            payload['转入币种'] = document.getElementById('cfFormTargetCurrency').value;
            payload['转出金额'] = parseFloat(document.getElementById('cfFormSourceAmount').value) || 0;
            payload['转入金额'] = parseFloat(document.getElementById('cfFormTargetAmount').value) || 0;
        } else {
            payload['转出币种'] = null;
            payload['转入币种'] = null;
            payload['转出金额'] = null;
            payload['转入金额'] = null;
        }

        if (!payload['日期'] || !payload['账户'] || !payload['持有人'] || !payload['类型']) {
            errorEl.textContent = '请填写所有必填字段';
            errorEl.classList.remove('hidden');
            return;
        }
        if (!isExchange && !payload['金额']) {
            errorEl.textContent = '请填写金额';
            errorEl.classList.remove('hidden');
            return;
        }
        if (isExchange) {
            if (!payload['转出币种'] || !payload['转入币种'] || !payload['转出金额'] || !payload['转入金额']) {
                errorEl.textContent = '请填写货币兑换信息';
                errorEl.classList.remove('hidden');
                return;
            }
        }

        try {
            var editId = document.getElementById('cfEditId').value;
            var res;
            if (editId) {
                res = await updateCapitalFlow(editId, payload);
            } else {
                res = await createCapitalFlow(payload);
            }
            if (res.success) {
                hideCfModal();
                loadCapitalFlowList();
                loadAccountSummary();
            } else {
                errorEl.textContent = res.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        } catch (err) {
            errorEl.textContent = err.message || '保存失败';
            errorEl.classList.remove('hidden');
        }
    });

    document.getElementById('cfFormAccount').addEventListener('change', function() {
        autoFillCfPartner('account');
    });
    document.getElementById('cfFormHolder').addEventListener('change', function() {
        autoFillCfPartner('holder');
    });

    document.getElementById('cfFormType').addEventListener('change', function() {
        toggleExchangeFields(this.value);
    });

    document.querySelectorAll('#cfTableContainer th.sortable-header').forEach(function(th) {
        th.addEventListener('click', function() {
            var field = th.dataset.cfSort;
            if (!field) return;
            if (cfSortField === field) {
                cfSortOrder = cfSortOrder === 'asc' ? 'desc' : 'asc';
            } else {
                cfSortField = field;
                cfSortOrder = 'desc';
            }
            cfCurrentPage = 0;
            loadCapitalFlowList();
        });
    });

    renderPagination('cfPagination');
    bindPaginationEvents('cfPagination', {
        onFirst: function() { cfCurrentPage = 0; loadCapitalFlowList(); },
        onPrev: function() { if (cfCurrentPage > 0) { cfCurrentPage--; loadCapitalFlowList(); } },
        onNext: function() { var tp = Math.ceil(cfTotal / cfPageSize); if (cfCurrentPage < tp - 1) { cfCurrentPage++; loadCapitalFlowList(); } },
        onLast: function() { cfCurrentPage = Math.max(0, Math.ceil(cfTotal / cfPageSize) - 1); loadCapitalFlowList(); },
        onPageSizeChange: function(newSize) { cfPageSize = newSize; cfCurrentPage = 0; loadCapitalFlowList(); }
    });
}

window._tabInit = window._tabInit || {};
window._tabInit['capital-flows'] = async function initCapitalFlowsTab() {
    initCapitalFlowsPage();
    return;
    // 以下为旧代码（dead code，保留供参考后删除）
    loadCapitalFlowOptions();
    loadCapitalFlowList();
    loadAccountSummary();

    // Search
    document.getElementById('searchCapitalFlowBtn').addEventListener('click', function() {
        cfCurrentPage = 0;
        loadCapitalFlowList();
    });

    // Reset
    document.getElementById('resetCapitalFlowFilterBtn').addEventListener('click', function() {
        document.getElementById('cfFilterAccount').value = '';
        document.getElementById('cfFilterHolder').value = '';
        document.getElementById('cfFilterType').value = '';
        document.getElementById('cfFilterDateStart').value = '';
        document.getElementById('cfFilterDateEnd').value = '';
        cfCurrentPage = 0;
        loadCapitalFlowList();
    });

    // Add button
    document.getElementById('addCapitalFlowBtn').addEventListener('click', function() {
        showCfModal('add');
    });

    // Cancel modal
    document.getElementById('cancelCfBtn').addEventListener('click', hideCfModal);

    // Save form
    document.getElementById('cfForm').addEventListener('submit', async function(e) {
        e.preventDefault();
        var errorEl = document.getElementById('cfFormError');
        errorEl.classList.add('hidden');

        var flowType = document.getElementById('cfFormType').value;
        var isExchange = flowType === '货币兑换';
        var payload = {
            '日期': document.getElementById('cfFormDate').value,
            '账户': document.getElementById('cfFormAccount').value.trim(),
            '持有人': document.getElementById('cfFormHolder').value.trim(),
            '类型': flowType,
            '金额': isExchange
                ? (parseFloat(document.getElementById('cfFormSourceAmount').value) || 0)
                : (parseFloat(document.getElementById('cfFormAmount').value) || 0),
            '币种': isExchange
                ? document.getElementById('cfFormSourceCurrency').value
                : document.getElementById('cfFormCurrency').value,
            '手续费': parseFloat(document.getElementById('cfFormFee').value) || 0,
            '备注': document.getElementById('cfFormRemark').value.trim() || null
        };

        // 货币兑换字段
        if (isExchange) {
            payload['转出币种'] = document.getElementById('cfFormSourceCurrency').value;
            payload['转入币种'] = document.getElementById('cfFormTargetCurrency').value;
            payload['转出金额'] = parseFloat(document.getElementById('cfFormSourceAmount').value) || 0;
            payload['转入金额'] = parseFloat(document.getElementById('cfFormTargetAmount').value) || 0;
        } else {
            payload['转出币种'] = null;
            payload['转入币种'] = null;
            payload['转出金额'] = null;
            payload['转入金额'] = null;
        }

        // Validate required
        if (!payload['日期'] || !payload['账户'] || !payload['持有人'] || !payload['类型']) {
            errorEl.textContent = '请填写所有必填字段';
            errorEl.classList.remove('hidden');
            return;
        }
        if (!isExchange && !payload['金额']) {
            errorEl.textContent = '请填写金额';
            errorEl.classList.remove('hidden');
            return;
        }
        if (isExchange) {
            if (!payload['转出币种'] || !payload['转入币种'] || !payload['转出金额'] || !payload['转入金额']) {
                errorEl.textContent = '货币兑换需填写转出币种、转入币种、转出金额和转入金额';
                errorEl.classList.remove('hidden');
                return;
            }
        }

        var editId = document.getElementById('cfEditId').value;
        try {
            var res;
            if (editId) {
                res = await updateCapitalFlow(parseInt(editId), payload);
            } else {
                res = await createCapitalFlow(payload);
            }
            if (res.success) {
                hideCfModal();
                loadCapitalFlowList();
                loadCapitalFlowOptions();
                loadAccountSummary();
            } else {
                throw new Error(res.message || '保存失败');
            }
        } catch (e) {
            errorEl.textContent = e.message || '保存失败';
            errorEl.classList.remove('hidden');
        }
    });

    // Account/holder cross-filtering in form
    document.getElementById('cfFormAccount').addEventListener('change', function() {
        autoFillCfPartner('account');
    });
    document.getElementById('cfFormHolder').addEventListener('change', function() {
        autoFillCfPartner('holder');
    });

    // Toggle exchange fields based on type selection
    document.getElementById('cfFormType').addEventListener('change', function() {
        toggleExchangeFields(this.value);
    });

    // Sort headers
    document.querySelectorAll('#cfTableContainer th.sortable-header').forEach(function(th) {
        th.addEventListener('click', function() {
            var field = th.dataset.cfSort;
            if (!field) return;
            if (cfSortField === field) {
                cfSortOrder = cfSortOrder === 'asc' ? 'desc' : 'asc';
            } else {
                cfSortField = field;
                cfSortOrder = 'desc';
            }
            cfCurrentPage = 0;
            loadCapitalFlowList();
        });
    });

    // Pagination
    renderPagination('cfPagination');
    bindPaginationEvents('cfPagination', {
        onFirst: function() { cfCurrentPage = 0; loadCapitalFlowList(); },
        onPrev: function() { if (cfCurrentPage > 0) { cfCurrentPage--; loadCapitalFlowList(); } },
        onNext: function() { var tp = Math.ceil(cfTotal / cfPageSize); if (cfCurrentPage < tp - 1) { cfCurrentPage++; loadCapitalFlowList(); } },
        onLast: function() { cfCurrentPage = Math.max(0, Math.ceil(cfTotal / cfPageSize) - 1); loadCapitalFlowList(); },
        onPageSizeChange: function(newSize) { cfPageSize = newSize; cfCurrentPage = 0; loadCapitalFlowList(); }
    });

};
