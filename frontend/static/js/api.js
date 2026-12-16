/**
 * API module — fetch wrappers and endpoint helpers
 * All API calls go through this module for consistent error handling and auth
 */

let apiBaseUrl = '';

/**
 * Auto-detect API base URL based on environment
 */
async function detectApiBaseUrl() {
    const currentHost = window.location.hostname;
    if (currentHost.includes('localhost') || currentHost.includes('127.0.0.1')) {
        apiBaseUrl = window.location.origin;
    } else {
        apiBaseUrl = '';
    }
}

/**
 * Fetch with error handling and auth token injection
 * @param {string} url - endpoint path (e.g. '/api/login')
 * @param {object} options - fetch options
 * @returns {Promise<Response>}
 */
async function fetchWithErrorHandling(url, options = {}) {
    const fullUrl = apiBaseUrl ? `${apiBaseUrl}${url}` : url;

    const token = localStorage.getItem('authToken');
    if (token) {
        options.headers = {
            ...options.headers,
            'Authorization': `Bearer ${token}`
        };
    }

    let response;
    try {
        response = await fetch(fullUrl, options);
    } catch (networkError) {
        console.error('网络请求失败:', fullUrl, networkError);
        throw new Error('网络连接失败，请检查服务器是否正常运行（' + fullUrl + '）');
    }

    if (!response.ok) {
        if (response.status === 429) {
            const retryAfter = response.headers.get('Retry-After') || '60';
            throw new Error(`请求过于频繁，请 ${retryAfter} 秒后再试`);
        }

        let msg;
        try {
            const errorData = await response.json();
            msg = errorData.message || errorData.detail || `HTTP错误: ${response.status}`;
        } catch (e) {
            // JSON 解析失败，使用通用错误信息
            msg = `HTTP错误: ${response.status}`;
        }

        // 被踢出（token_version 不匹配）：清除认证信息并跳转到登录页
        if (response.status === 401 && msg.includes('已在其他设备登录')) {
            localStorage.removeItem('authToken');
            localStorage.removeItem('tokenExpiresAt');
            localStorage.removeItem('lastActivity');
            localStorage.removeItem('username');
            localStorage.removeItem('userRole');
            window.location.href = '/login.html?reason=kicked';
        }

        throw new Error(msg);
    }

    return response;
}

/**
 * Parse JSON response safely
 * @param {Response} response
 * @returns {Promise<object>}
 */
async function parseResponse(response) {
    const contentType = response.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
        return await response.json();
    } else {
        const text = await response.text();
        const errorMatch = text.match(/<title>([^<]+)<\/title>/);
        const errorTitle = errorMatch ? errorMatch[1] : '服务器错误';
        return {
            success: false,
            message: `服务器错误: ${errorTitle}`,
            rawResponse: text
        };
    }
}

// --- Convenience methods ---

async function apiGet(endpoint) {
    return fetchWithErrorHandling(endpoint, { method: 'GET' });
}

async function apiPost(endpoint, body) {
    return fetchWithErrorHandling(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
}

async function apiPut(endpoint, body) {
    return fetchWithErrorHandling(endpoint, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
}

async function apiPatch(endpoint, body) {
    return fetchWithErrorHandling(endpoint, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
}

async function apiDelete(endpoint) {
    return fetchWithErrorHandling(endpoint, { method: 'DELETE' });
}

// --- Auth endpoints ---

async function login(username, password) {
    return apiPost('/api/login', { username, password });
}

async function getCurrentUser() {
    const response = await apiGet('/api/me');
    return parseResponse(response);
}

async function changePassword(oldPassword, newPassword) {
    const response = await apiPost('/api/change-password', {
        old_password: oldPassword,
        new_password: newPassword
    });
    return parseResponse(response);
}

async function changeSelfPassword(newPassword) {
    const response = await apiPost('/api/me/password', {
        new_password: newPassword
    });
    return parseResponse(response);
}

async function refreshToken() {
    const response = await apiPost('/api/refresh', {});
    return parseResponse(response);
}

async function logoutApi() {
    const response = await apiPost('/api/logout', {});
    return parseResponse(response);
}

// --- Admin endpoints ---

async function getUsers() {
    const response = await apiGet('/api/admin/users');
    return parseResponse(response);
}

async function createUser(userData) {
    const response = await apiPost('/api/admin/users', userData);
    return parseResponse(response);
}

async function updateUser(username, userData) {
    const response = await apiPut(`/api/admin/users/${username}`, userData);
    return parseResponse(response);
}

async function deleteUser(username) {
    const response = await apiDelete(`/api/admin/users/${username}`);
    return parseResponse(response);
}

async function toggleUserStatus(username, status) {
    const response = await apiPut(`/api/admin/users/${username}`, { status });
    return parseResponse(response);
}

// --- Login Logs endpoints ---

async function getLoginLogs(params = {}) {
    const query = new URLSearchParams();
    if (params.username) query.append('username', params.username);
    if (params.page !== undefined) query.append('page', params.page);
    if (params.page_size !== undefined) query.append('page_size', params.page_size);
    const qs = query.toString();
    const response = await apiGet('/api/admin/login-logs' + (qs ? '?' + qs : ''));
    return parseResponse(response);
}

async function getLoginLogDetail(logId) {
    const response = await apiGet(`/api/admin/login-logs/${logId}`);
    return parseResponse(response);
}

// --- User Account Binding endpoints ---

async function getBindings(account = '', holder = '', username = '') {
    const params = new URLSearchParams();
    if (account) params.append('account', account);
    if (holder) params.append('holder', holder);
    if (username) params.append('username', username);
    const qs = params.toString();
    const endpoint = '/api/admin/bindings' + (qs ? '?' + qs : '');
    const response = await apiGet(endpoint);
    return parseResponse(response);
}

async function createBinding(bindingData) {
    const response = await apiPost('/api/admin/bindings', bindingData);
    return parseResponse(response);
}

async function updateBinding(username, account, holder, startDate, bindingData) {
    const response = await apiPut(
        `/api/admin/bindings/${encodeURIComponent(username)}/${encodeURIComponent(account)}/${encodeURIComponent(holder)}/${encodeURIComponent(startDate)}`,
        bindingData
    );
    return parseResponse(response);
}

async function deleteBinding(username, account, holder, startDate) {
    const response = await apiDelete(
        `/api/admin/bindings/${encodeURIComponent(username)}/${encodeURIComponent(account)}/${encodeURIComponent(holder)}/${encodeURIComponent(startDate)}`
    );
    return parseResponse(response);
}

async function batchSaveBindings(payload) {
    const response = await apiPost('/api/admin/bindings/batch', payload);
    return parseResponse(response);
}

async function deleteBindingGroup(account, holder, startDate) {
    const response = await apiDelete(
        `/api/admin/bindings/group/${encodeURIComponent(account)}/${encodeURIComponent(holder)}/${encodeURIComponent(startDate)}`
    );
    return parseResponse(response);
}

async function getMyRatios(date = '') {
    const params = date ? `?date=${encodeURIComponent(date)}` : '';
    const response = await apiGet('/api/bindings/my-ratios' + params);
    return parseResponse(response);
}

// --- Investment endpoints ---

async function getInitData() {
    const response = await apiGet('/api/init');
    return parseResponse(response);
}

async function getAvailableDates() {
    const response = await apiGet('/api/available-dates');
    return parseResponse(response);
}

async function getFiltersByDate(date, portfolioType = '', portfolioSubtype = '', currency = '') {
    const requestBody = { date };
    if (portfolioType) {
        requestBody.portfolioType = portfolioType;
    }
    if (portfolioSubtype) {
        requestBody.portfolioSubtype = portfolioSubtype;
    }
    if (currency) {
        requestBody.currency = currency;
    }
    const response = await apiPost('/api/filters-by-date', requestBody);
    return parseResponse(response);
}

async function getFiltersByDateRange(startDate, endDate, portfolioType = '', portfolioSubtype = '', currency = '') {
    const requestBody = {
        start_date: startDate,
        end_date: endDate
    };
    if (portfolioType) {
        requestBody.portfolioType = portfolioType;
    }
    if (portfolioSubtype) {
        requestBody.portfolioSubtype = portfolioSubtype;
    }
    if (currency) {
        requestBody.currency = currency;
    }
    const response = await apiPost('/api/filters-by-date-range', requestBody);
    return parseResponse(response);
}

async function getHoldersByAccount(account, portfolioType = '', portfolioSubtype = '') {
    const requestBody = { account };
    if (portfolioType) {
        requestBody.portfolioType = portfolioType;
    }
    if (portfolioSubtype) {
        requestBody.portfolioSubtype = portfolioSubtype;
    }
    const response = await apiPost('/api/holders-by-account', requestBody);
    return parseResponse(response);
}

async function getAccountsByHolder(holder, portfolioType = '', portfolioSubtype = '') {
    const requestBody = { holder };
    if (portfolioType) {
        requestBody.portfolioType = portfolioType;
    }
    if (portfolioSubtype) {
        requestBody.portfolioSubtype = portfolioSubtype;
    }
    const response = await apiPost('/api/accounts-by-holder', requestBody);
    return parseResponse(response);
}

async function getInvestmentData(params) {
    const response = await apiPost('/api/investment-data', params);
    return parseResponse(response);
}

async function getDailyReturns(params) {
    const response = await apiPost('/api/daily-收益', params);
    return parseResponse(response);
}

// --- Trade Record endpoints ---

async function getAssetCodes() {
    const response = await apiGet('/api/admin/asset-codes');
    return parseResponse(response);
}

async function getAssetCode(code) {
    const response = await apiGet(`/api/admin/asset-codes/${encodeURIComponent(code)}`);
    return parseResponse(response);
}

async function getAssetCodeFull(code) {
    const response = await apiGet(`/api/admin/asset-codes/${encodeURIComponent(code)}/full`);
    return parseResponse(response);
}

async function createAssetCode(assetData) {
    const response = await apiPost('/api/admin/asset-codes', assetData);
    return parseResponse(response);
}

async function updateAssetCode(code, assetData) {
    const response = await apiPut(`/api/admin/asset-codes/${encodeURIComponent(code)}`, assetData);
    return parseResponse(response);
}

async function deleteAssetCode(code) {
    const response = await apiDelete(`/api/admin/asset-codes/${encodeURIComponent(code)}`);
    return parseResponse(response);
}

async function listAssetCodesPaginated(filterData) {
    const response = await apiPost('/api/admin/asset-codes/list', filterData);
    return parseResponse(response);
}

async function getAssetCodeOptions() {
    const response = await apiGet('/api/admin/asset-codes/options');
    return parseResponse(response);
}

async function getTradeOptions() {
    const response = await apiGet('/api/admin/trade-options');
    return parseResponse(response);
}

async function listTrades(filterData) {
    const response = await apiPost('/api/admin/trades', filterData);
    return parseResponse(response);
}

async function getTrade(tradeId) {
    const response = await apiGet(`/api/admin/trades/${tradeId}`);
    return parseResponse(response);
}

async function checkDuplicateTrade(tradeData) {
    const response = await apiPost('/api/admin/trades/check-duplicate', tradeData);
    return parseResponse(response);
}

async function createTrade(tradeData) {
    const response = await apiPost('/api/admin/trades/create', tradeData);
    return parseResponse(response);
}

async function updateTrade(tradeId, tradeData) {
    const response = await apiPut(`/api/admin/trades/${tradeId}`, tradeData);
    return parseResponse(response);
}

async function deleteTrade(tradeId) {
    const response = await apiDelete(`/api/admin/trades/${tradeId}`);
    return parseResponse(response);
}

async function checkTradeDate(date) {
    const response = await apiGet(`/api/admin/trade-dates/${encodeURIComponent(date)}`);
    return parseResponse(response);
}

async function getTradeInitData() {
    const response = await apiGet('/api/admin/trade-init');
    return parseResponse(response);
}

async function getDefaultTrades(filterData = {}) {
    const response = await apiPost('/api/admin/trades-default', filterData);
    return parseResponse(response);
}

async function syncAllScripts() {
    const response = await apiPost('/api/admin/sync-all');
    return parseResponse(response);
}

async function cancelSyncAll() {
    const response = await apiPost('/api/admin/sync-all/cancel');
    return parseResponse(response);
}

async function getSyncAllScriptsStatus() {
    const response = await apiGet('/api/admin/sync-all/status');
    return parseResponse(response);
}

async function syncMarketCalendar() {
    const response = await apiPost('/api/admin/market-calendar/sync');
    return parseResponse(response);
}

async function getMarketCalendarSyncStatus() {
    const response = await apiGet('/api/admin/market-calendar/sync/status');
    return parseResponse(response);
}

async function syncExchangeRate() {
    const response = await apiPost('/api/admin/exchange-rate/sync');
    return parseResponse(response);
}

async function getExchangeRateSyncStatus() {
    const response = await apiGet('/api/admin/exchange-rate/sync/status');
    return parseResponse(response);
}

async function syncNav() {
    const response = await apiPost('/api/admin/nav/sync');
    return parseResponse(response);
}

async function getNavSyncStatus() {
    const response = await apiGet('/api/admin/nav/sync/status');
    return parseResponse(response);
}

async function syncSnapshots() {
    const response = await apiPost('/api/admin/snapshots/sync');
    return parseResponse(response);
}

async function getSnapshotSyncStatus() {
    const response = await apiGet('/api/admin/snapshots/sync/status');
    return parseResponse(response);
}

// --- NAV Management endpoints ---

async function getNavOptions() {
    const response = await apiGet('/api/admin/nav/options');
    return parseResponse(response);
}

async function getNavMaxDates() {
    const response = await apiGet('/api/admin/nav/max-dates');
    return parseResponse(response);
}

async function listNavRecords(filterData) {
    const response = await apiPost('/api/admin/nav/list', filterData);
    return parseResponse(response);
}

async function createNavRecord(navData) {
    const response = await apiPost('/api/admin/nav', navData);
    return parseResponse(response);
}

async function updateNavRecord(code, date, navData) {
    const response = await apiPut(`/api/admin/nav/${encodeURIComponent(code)}/${encodeURIComponent(date)}`, navData);
    return parseResponse(response);
}

async function deleteNavRecord(code, date) {
    const response = await apiDelete(`/api/admin/nav/${encodeURIComponent(code)}/${encodeURIComponent(date)}`);
    return parseResponse(response);
}

// --- Data Check endpoints ---

async function runDataCheck() {
    const response = await apiPost('/api/admin/data-check', {});
    return parseResponse(response);
}

// --- Capital Flow endpoints ---

async function getCapitalFlows(filters) {
    const params = new URLSearchParams();
    if (filters.account) params.append('account', filters.account);
    if (filters.holder) params.append('holder', filters.holder);
    if (filters.flow_type) params.append('flow_type', filters.flow_type);
    if (filters.start_date) params.append('start_date', filters.start_date);
    if (filters.end_date) params.append('end_date', filters.end_date);
    if (filters.page !== undefined) params.append('page', filters.page);
    if (filters.page_size !== undefined) params.append('page_size', filters.page_size);
    if (filters.sort_field) params.append('sort_field', filters.sort_field);
    if (filters.sort_order) params.append('sort_order', filters.sort_order);
    const qs = params.toString();
    const endpoint = '/api/admin/capital-flows' + (qs ? '?' + qs : '');
    const response = await apiGet(endpoint);
    return parseResponse(response);
}

async function getCapitalFlowOptions() {
    const response = await apiGet('/api/admin/capital-flows/options');
    return parseResponse(response);
}

async function getAssetAccountOptions() {
    const response = await apiGet('/api/admin/asset-accounts/options');
    return parseResponse(response);
}

async function getAssetAccounts() {
    const response = await apiGet('/api/admin/asset-accounts');
    return parseResponse(response);
}

async function updateAssetAccount(id, data) {
    const response = await apiPatch('/api/admin/asset-accounts/' + id, data);
    return parseResponse(response);
}

async function createCapitalFlow(data) {
    const response = await apiPost('/api/admin/capital-flows', data);
    return parseResponse(response);
}

async function updateCapitalFlow(id, data) {
    const response = await apiPut('/api/admin/capital-flows/' + id, data);
    return parseResponse(response);
}

async function deleteCapitalFlow(id) {
    const response = await apiDelete('/api/admin/capital-flows/' + id);
    return parseResponse(response);
}

async function getCashBalance() {
    const response = await apiGet('/api/capital-flows/balance');
    return parseResponse(response);
}

async function getAccountSummary() {
    const response = await apiGet('/api/admin/capital-flows/account-summary');
    return parseResponse(response);
}

// ==================== 通用分页组件 ====================

/**
 * 生成分页 HTML 并渲染到指定容器
 * @param {string} containerId - 容器元素 ID
 */
function renderPagination(containerId) {
    const container = document.getElementById(containerId);
    if (!container || container.dataset.paginationRendered) return;
    container.innerHTML = `
        <div class="flex justify-between items-center mt-4 mb-4">
            <div class="flex items-center space-x-2">
                <button id="${containerId}First" class="px-3 py-1 border border-gray-300 rounded hover:bg-gray-50 text-sm disabled:opacity-50">首页</button>
                <button id="${containerId}Prev" class="px-3 py-1 border border-gray-300 rounded hover:bg-gray-50 text-sm disabled:opacity-50">上一页</button>
                <button id="${containerId}Next" class="px-3 py-1 border border-gray-300 rounded hover:bg-gray-50 text-sm disabled:opacity-50">下一页</button>
                <button id="${containerId}Last" class="px-3 py-1 border border-gray-300 rounded hover:bg-gray-50 text-sm disabled:opacity-50">末页</button>
            </div>
            <div class="flex items-center space-x-3">
                <span class="text-sm text-gray-500" id="${containerId}Info"></span>
                <select id="${containerId}Size" class="px-2 py-1 border border-gray-300 rounded text-sm focus:ring-2 focus:ring-primary focus:border-transparent">
                    <option value="20">20条/页</option>
                    <option value="50">50条/页</option>
                    <option value="100">100条/页</option>
                </select>
            </div>
        </div>`;
    container.dataset.paginationRendered = '1';
}

/**
 * 更新分页信息及按钮状态
 * @param {string} containerId
 * @param {number} currentPage - 0-based
 * @param {number} pageSize
 * @param {number} total
 */
function updatePagination(containerId, currentPage, pageSize, total) {
    const container = document.getElementById(containerId);
    if (!container) return;
    const totalPages = Math.ceil(total / pageSize) || 0;
    const start = currentPage * pageSize + 1;
    const end = Math.min((currentPage + 1) * pageSize, total);
    const infoEl = document.getElementById(`${containerId}Info`);
    if (infoEl) infoEl.textContent = total > 0 ? `显示 ${start}-${end} / 共 ${total} 条` : '';
    container.classList.toggle('hidden', total <= 0);
    const firstBtn = document.getElementById(`${containerId}First`);
    const prevBtn = document.getElementById(`${containerId}Prev`);
    const nextBtn = document.getElementById(`${containerId}Next`);
    const lastBtn = document.getElementById(`${containerId}Last`);
    if (firstBtn) firstBtn.disabled = currentPage <= 0;
    if (prevBtn) prevBtn.disabled = currentPage <= 0;
    if (nextBtn) nextBtn.disabled = currentPage >= totalPages - 1;
    if (lastBtn) lastBtn.disabled = currentPage >= totalPages - 1;
}

/**
 * 绑定分页按钮事件
 * @param {string} containerId
 * @param {object} handlers - { onFirst, onPrev, onNext, onLast, onPageSizeChange }
 */
function bindPaginationEvents(containerId, handlers) {
    const firstBtn = document.getElementById(`${containerId}First`);
    const prevBtn = document.getElementById(`${containerId}Prev`);
    const nextBtn = document.getElementById(`${containerId}Next`);
    const lastBtn = document.getElementById(`${containerId}Last`);
    const sizeSel = document.getElementById(`${containerId}Size`);

    if (firstBtn && handlers.onFirst) firstBtn.addEventListener('click', handlers.onFirst);
    if (prevBtn && handlers.onPrev) prevBtn.addEventListener('click', handlers.onPrev);
    if (nextBtn && handlers.onNext) nextBtn.addEventListener('click', handlers.onNext);
    if (lastBtn && handlers.onLast) lastBtn.addEventListener('click', handlers.onLast);
    if (sizeSel && handlers.onPageSizeChange) sizeSel.addEventListener('change', function() {
        handlers.onPageSizeChange(parseInt(this.value));
    });
}
