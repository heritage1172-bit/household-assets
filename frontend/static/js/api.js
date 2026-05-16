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
        apiBaseUrl = 'http://localhost:8000';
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

    const response = await fetch(fullUrl, options);

    if (!response.ok) {
        if (response.status === 429) {
            const retryAfter = response.headers.get('Retry-After') || '60';
            throw new Error(`请求过于频繁，请 ${retryAfter} 秒后再试`);
        }
        try {
            const errorData = await response.json();
            throw new Error(errorData.message || `HTTP错误: ${response.status}`);
        } catch (e) {
            if (e.message.startsWith('HTTP错误') || e.message.startsWith('请求过于频繁')) throw e;
            throw new Error(`HTTP错误: ${response.status}`);
        }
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

async function refreshToken() {
    const response = await apiPost('/api/refresh', {});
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

// --- Investment endpoints ---

async function getInitData() {
    const response = await apiGet('/api/init');
    return parseResponse(response);
}

async function getAvailableDates() {
    const response = await apiGet('/api/available-dates');
    return parseResponse(response);
}

async function getFiltersByDate(date, portfolioType = '', currency = '') {
    const requestBody = { date, portfolioType };
    if (currency) {
        requestBody.currency = currency;
    }
    const response = await apiPost('/api/filters-by-date', requestBody);
    return parseResponse(response);
}

async function getHoldersByAccount(account, portfolioType = '') {
    const response = await apiPost('/api/holders-by-account', { account, portfolioType });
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

async function listTrades(filterData) {
    const response = await apiPost('/api/admin/trades', filterData);
    return parseResponse(response);
}

async function getTrade(tradeId) {
    const response = await apiGet(`/api/admin/trades/${tradeId}`);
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

async function getDefaultTrades() {
    const response = await apiGet('/api/admin/trades-default');
    return parseResponse(response);
}

async function syncAllScripts() {
    const response = await apiPost('/api/admin/sync-all');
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
