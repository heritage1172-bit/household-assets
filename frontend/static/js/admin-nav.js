// ==================== 净值管理 ====================

let currentNavPage = 0;
let navPageSize = 20;
let navTotal = 0;
let navSortField = null;
let navSortOrder = 'desc';
let navDeleteTarget = null;
let navMaxDates = {};

async function loadNavOptions() {
    try {
        const res = await getNavOptions();
        if (res.success && res.data) {
            fillDatalist('navFilterKeywordList', res.data.codes || []);
            fillDatalist('navFormCodeList', res.data.codes || []);

            const marketSelect = document.getElementById('navFilterMarket');
            if (marketSelect) {
                const currentValue = marketSelect.value;
                marketSelect.innerHTML = '<option value="">全部</option>';
                (res.data.markets || []).forEach(function(m) {
                    const opt = document.createElement('option');
                    opt.value = m;
                    opt.textContent = m;
                    marketSelect.appendChild(opt);
                });
                marketSelect.value = currentValue;
            }
        }
    } catch (e) {
        console.error('加载净值筛选选项失败:', e);
    }
}

async function loadNavMaxDates() {
    try {
        const res = await getNavMaxDates();
        if (res.success && res.data) {
            navMaxDates = res.data;
            const dates = Object.values(navMaxDates).filter(Boolean);
            if (dates.length > 0) {
                dates.sort();
                document.getElementById('navFilterDateStart').value = dates[0];
                document.getElementById('navFilterDateEnd').value = dates[dates.length - 1];
            }
        }
    } catch (e) {
        console.error('获取最大交易日失败:', e);
    }
}

async function loadNavList() {
    document.getElementById('navLoadingOverlay').classList.remove('hidden');

    const filters = {
        keyword: document.getElementById('navFilterKeyword').value.trim() || undefined,
        market: document.getElementById('navFilterMarket').value || undefined,
        date_start: document.getElementById('navFilterDateStart').value || undefined,
        date_end: document.getElementById('navFilterDateEnd').value || undefined,
        page: currentNavPage,
        page_size: navPageSize,
        sort_field: navSortField || undefined,
        sort_order: navSortOrder || undefined
    };

    try {
        const res = await listNavRecords(filters);
        if (res.success) {
            navTotal = res.total || 0;
            renderNavTable(res.data || []);
        } else {
            throw new Error(res.message || '查询失败');
        }
    } catch (e) {
        document.getElementById('navTableBody').innerHTML = '';
        document.getElementById('navEmptyState').classList.remove('hidden');
        updatePagination('navPagination', currentNavPage, navPageSize, 0);
        console.error('加载净值列表失败:', e);
    } finally {
        document.getElementById('navLoadingOverlay').classList.add('hidden');
    }
}

function renderNavTable(rows) {
    const tbody = document.getElementById('navTableBody');
    tbody.innerHTML = '';

    if (!rows.length) {
        document.getElementById('navEmptyState').classList.remove('hidden');
        updatePagination('navPagination', currentNavPage, navPageSize, 0);
        return;
    }
    document.getElementById('navEmptyState').classList.add('hidden');

    document.querySelectorAll('#navTableContainer .sort-indicator').forEach(function(el) {
        el.classList.remove('desc', 'asc');
    });
    if (navSortField) {
        const activeTh = document.querySelector('#navTableContainer th[data-nav-sort="' + navSortField.replace(/"/g, '\\"') + '"] .sort-indicator');
        if (activeTh) activeTh.classList.add(navSortOrder);
    }

    rows.forEach(function(r) {
        const tr = document.createElement('tr');
        tr.className = 'hover:bg-gray-50 transition-colors';

        const code = r.代码 || '';
        const name = r.名称 || '';
        const dateRaw = r.日期 || '';
        const dateStr = typeof dateRaw === 'string' ? dateRaw.slice(0, 10) : String(dateRaw).slice(0, 10);
        const navValue = r.净值 != null ? Number(r.净值).toFixed(4) : '';

        tr.innerHTML =
            '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap font-mono font-medium">' + escapeHtml(code) + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">' + escapeHtml(name) + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">' + escapeHtml(dateStr) + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap text-right font-mono">' + escapeHtml(navValue) + '</td>' +
            '<td class="px-2 py-2 text-[13px] text-center whitespace-nowrap">' +
                '<button class="nav-copy-btn text-secondary hover:underline mr-1" data-code="' + escapeHtml(code) + '" data-name="' + escapeHtml(name) + '" data-date="' + escapeHtml(dateStr) + '" data-nav="' + escapeHtml(navValue) + '">复制</button>' +
                '<button class="nav-edit-btn text-primary hover:underline mr-1" data-code="' + escapeHtml(code) + '" data-name="' + escapeHtml(name) + '" data-date="' + escapeHtml(dateStr) + '" data-nav="' + escapeHtml(navValue) + '">编辑</button>' +
                '<button class="nav-delete-btn text-danger hover:underline" data-code="' + escapeHtml(code) + '" data-date="' + escapeHtml(dateStr) + '">删除</button>' +
            '</td>';
        tbody.appendChild(tr);
    });

    tbody.querySelectorAll('.nav-copy-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            showNavModal('copy', btn.dataset.code, btn.dataset.date, btn.dataset.nav, btn.dataset.name);
        });
    });
    tbody.querySelectorAll('.nav-edit-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            showNavModal('edit', btn.dataset.code, btn.dataset.date, btn.dataset.nav, btn.dataset.name);
        });
    });
    tbody.querySelectorAll('.nav-delete-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            showNavDeleteConfirm(btn.dataset.code, btn.dataset.date);
        });
    });

    updatePagination('navPagination', currentNavPage, navPageSize, navTotal);
}

function showNavModal(mode, code, date, navValue, name) {
    document.getElementById('navFormError').classList.add('hidden');
    document.getElementById('navForm').reset();
    document.getElementById('navEditMode').value = '';
    document.getElementById('navEditOrigCode').value = '';
    document.getElementById('navEditOrigDate').value = '';

    const codeInput = document.getElementById('navFormCode');
    const nameInput = document.getElementById('navFormName');
    const dateInput = document.getElementById('navFormDate');
    const valueInput = document.getElementById('navFormValue');
    const titleEl = document.getElementById('navModalTitle');

    if (mode === 'edit') {
        titleEl.textContent = '编辑净值';
        document.getElementById('navEditMode').value = 'edit';
        document.getElementById('navEditOrigCode').value = code;
        document.getElementById('navEditOrigDate').value = date;
        codeInput.value = code;
        codeInput.disabled = true;
        codeInput.classList.add('bg-gray-100', 'cursor-not-allowed');
        nameInput.value = name || '';
        dateInput.value = date;
        dateInput.disabled = true;
        dateInput.classList.add('bg-gray-100', 'cursor-not-allowed');
        valueInput.value = navValue;
    } else if (mode === 'copy') {
        titleEl.textContent = '复制净值';
        codeInput.value = code;
        codeInput.disabled = false;
        codeInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
        nameInput.value = name || '';
        dateInput.value = '';
        dateInput.disabled = false;
        dateInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
        valueInput.value = navValue;
    } else {
        titleEl.textContent = '新增净值';
        codeInput.disabled = false;
        codeInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
        nameInput.value = '';
        dateInput.disabled = false;
        dateInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
    }

    document.getElementById('navModal').classList.remove('hidden');
}

function hideNavModal() {
    document.getElementById('navModal').classList.add('hidden');
}

async function saveNav() {
    const errorEl = document.getElementById('navFormError');
    errorEl.classList.add('hidden');

    const editMode = document.getElementById('navEditMode').value;
    const code = document.getElementById('navFormCode').value.trim();
    const date = document.getElementById('navFormDate').value;
    const navValue = parseFloat(document.getElementById('navFormValue').value);

    if (!code) {
        errorEl.textContent = '代码为必填项';
        errorEl.classList.remove('hidden');
        return;
    }
    if (!date) {
        errorEl.textContent = '日期为必填项';
        errorEl.classList.remove('hidden');
        return;
    }
    if (isNaN(navValue) || navValue < 0) {
        errorEl.textContent = '请输入有效的净值（非负数）';
        errorEl.classList.remove('hidden');
        return;
    }

    try {
        if (editMode === 'edit') {
            const origCode = document.getElementById('navEditOrigCode').value;
            const origDate = document.getElementById('navEditOrigDate').value;
            await updateNavRecord(origCode, origDate, { nav_value: navValue });
        } else {
            await createNavRecord({ code: code, date: date, nav_value: navValue });
        }

        hideNavModal();
        loadNavList();
    } catch (e) {
        errorEl.textContent = e.message || '保存失败';
        errorEl.classList.remove('hidden');
    }
}

function showNavDeleteConfirm(code, date) {
    navDeleteTarget = { code: code, date: date };
    showDeleteConfirm(
        '确定要删除代码 "' + code + '" 在 ' + date + ' 的净值记录吗？删除后，快照表中该代码在此日期及之后的净值将被清空。',
        async function() {
            if (!navDeleteTarget) return;
            try {
                const res = await deleteNavRecord(navDeleteTarget.code, navDeleteTarget.date);
                navDeleteTarget = null;
                if (res.success) { currentNavPage = 0; loadNavList(); }
                else { alert(res.message || '删除失败'); }
            } catch (e) { alert('删除失败: ' + e.message); }
        }
    );
}

async function resetNavFilters() {
    document.getElementById('navFilterKeyword').value = '';
    document.getElementById('navFilterMarket').value = '';
    document.getElementById('navFilterDateStart').value = '';
    document.getElementById('navFilterDateEnd').value = '';

    currentNavPage = 0;
    navSortField = null;
    navSortOrder = 'desc';
    loadNavList();
}

// ==================== 页面入口（独立页面模式） ====================
function initNavPage() {
    loadNavOptions();
    loadNavList();

    // 统一的日期选择器（不限制交易日，支持手动输入）
    createDatePicker('#navFilterDateStart', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });
    createDatePicker('#navFilterDateEnd', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });

    document.getElementById('addNavBtn').addEventListener('click', function() {
        showNavModal('create', '', '', '', '');
    });

    document.getElementById('searchNavBtn').addEventListener('click', function() {
        currentNavPage = 0;
        navSortField = null;
        navSortOrder = 'desc';
        loadNavList();
    });

    document.getElementById('resetNavFilterBtn').addEventListener('click', resetNavFilters);

    renderPagination('navPagination');
    bindPaginationEvents('navPagination', {
        onFirst: () => { if (currentNavPage > 0) { currentNavPage = 0; loadNavList(); } },
        onPrev: () => { if (currentNavPage > 0) { currentNavPage--; loadNavList(); } },
        onNext: () => { if ((currentNavPage + 1) * navPageSize < navTotal) { currentNavPage++; loadNavList(); } },
        onLast: () => { const lp = Math.ceil(navTotal / navPageSize) - 1; if (currentNavPage < lp) { currentNavPage = lp; loadNavList(); } },
        onPageSizeChange: (newSize) => { navPageSize = newSize; currentNavPage = 0; loadNavList(); }
    });

    document.getElementById('navTableContainer').addEventListener('click', function(e) {
        const th = e.target.closest('.sortable-header');
        if (!th) return;
        const field = th.dataset.navSort;
        if (navSortField === field) {
            navSortOrder = navSortOrder === 'desc' ? 'asc' : 'desc';
        } else {
            navSortField = field;
            navSortOrder = 'desc';
        }
        currentNavPage = 0;
        loadNavList();
    });

    document.getElementById('cancelNavBtn').addEventListener('click', hideNavModal);
    document.getElementById('navForm').addEventListener('submit', function(e) {
        e.preventDefault();
        saveNav();
    });

    document.getElementById('navFormCode').addEventListener('blur', async function() {
        const code = this.value.trim();
        const nameInput = document.getElementById('navFormName');
        if (!code || nameInput.value.trim()) return;
        try {
            const response = await apiGet('/api/admin/asset-codes/' + encodeURIComponent(code));
            const res = parseResponse(response);
            if (res.success && res.data && res.data['名称']) {
                nameInput.value = res.data['名称'];
            }
        } catch (e) {
            // 静默失败
        }
    });
}

// _tabInit 兼容保留（供旧 Tab 切换使用，直接委托给 initNavPage）
window._tabInit = window._tabInit || {};
window._tabInit['nav'] = async function initNavTab() {
    initNavPage();
};
