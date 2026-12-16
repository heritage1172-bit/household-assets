/**
 * Auth module — JWT handling, activity-based session timeout, auto-logout
 * Used by all pages for authentication and authorization
 */

const TOKEN_KEY = 'authToken';
const TOKEN_EXPIRES_KEY = 'tokenExpiresAt';
const LAST_ACTIVITY_KEY = 'lastActivity';
const USERNAME_KEY = 'username';
const ROLE_KEY = 'userRole';

const SESSION_TIMEOUT_MS = 60 * 60 * 1000;
const TOKEN_REFRESH_THRESHOLD = 10 * 60 * 1000;
const TOKEN_REFRESH_MIN_INTERVAL = 5 * 60 * 1000;
const CHECK_INTERVAL_MS = 30 * 1000;

let activityCheckTimer = null;
let listenersBound = false;
let lastRefreshAttempt = 0;
let isLoggingOut = false;

function parseStoredTimestamp(key) {
    const value = localStorage.getItem(key);
    if (!value || !/^\d+$/.test(value)) return null;

    const timestamp = Number(value);
    return Number.isSafeInteger(timestamp) ? timestamp : null;
}

function updateLastActivity() {
    if (!localStorage.getItem(TOKEN_KEY)) return;

    const tokenExpiresAt = parseStoredTimestamp(TOKEN_EXPIRES_KEY);
    if (!tokenExpiresAt || Date.now() > tokenExpiresAt) {
        doLogout('登录已过期，请重新登录');
        return;
    }

    const lastActivity = parseStoredTimestamp(LAST_ACTIVITY_KEY);
    if (lastActivity && Date.now() - lastActivity > SESSION_TIMEOUT_MS) {
        doLogout('会话已超时，请重新登录');
        return;
    }

    localStorage.setItem(LAST_ACTIVITY_KEY, Date.now().toString());
}

function bindActivityListeners() {
    if (listenersBound) return;
    listenersBound = true;

    ['click', 'keydown', 'scroll', 'mousemove'].forEach(function (eventName) {
        document.addEventListener(eventName, updateLastActivity, { passive: true });
    });
    document.addEventListener('visibilitychange', handleVisibilityChange);
}

function handleVisibilityChange() {
    if (!document.hidden) {
        checkSession();
    }
}

function clearAuthStorage() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(TOKEN_EXPIRES_KEY);
    localStorage.removeItem(LAST_ACTIVITY_KEY);
    localStorage.removeItem(USERNAME_KEY);
    localStorage.removeItem(ROLE_KEY);
}

function showAlertDialog(message, onClose) {
    if (!document || typeof document.createElement !== 'function' || !document.body) {
        if (typeof alert === 'function') {
            alert(message);
        }
        if (onClose) onClose();
        return;
    }

    const overlay = document.createElement('div');
    overlay.className = 'fixed inset-0 z-50 flex items-center justify-center';
    overlay.innerHTML = `
        <div class="absolute inset-0 bg-black/50" style="backdrop-filter: blur(8px);"></div>
        <div class="relative bg-white rounded-2xl shadow-xl w-full max-w-sm mx-4 p-6 text-center">
            <p class="text-gray-700 text-base mb-6">${message}</p>
            <button id="alertOkBtn" class="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors">确定</button>
        </div>
    `;
    document.body.appendChild(overlay);

    overlay.querySelector('#alertOkBtn').addEventListener('click', function() {
        document.body.removeChild(overlay);
        if (onClose) onClose();
    });
}

function showConfirmDialog(message, onConfirm, onCancel) {
    if (!document || typeof document.createElement !== 'function' || !document.body) {
        if (typeof onConfirm === 'function') onConfirm();
        return;
    }

    const overlay = document.createElement('div');
    overlay.className = 'fixed inset-0 z-50 flex items-center justify-center';
    overlay.innerHTML = `
        <div class="absolute inset-0 bg-black/50" style="backdrop-filter: blur(8px);"></div>
        <div class="relative bg-white rounded-2xl shadow-xl w-full max-w-sm mx-4 p-6 text-center">
            <p class="text-gray-700 text-base mb-6">${message}</p>
            <div class="flex justify-center gap-3">
                <button id="confirmCancelBtn" class="px-6 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 transition-colors">取消</button>
                <button id="confirmOkBtn" class="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors">确定</button>
            </div>
        </div>
    `;
    document.body.appendChild(overlay);

    overlay.querySelector('#confirmCancelBtn').addEventListener('click', function() {
        document.body.removeChild(overlay);
        if (onCancel) onCancel();
    });
    overlay.querySelector('#confirmOkBtn').addEventListener('click', function() {
        document.body.removeChild(overlay);
        if (onConfirm) onConfirm();
    });
}

async function doLogout(reason) {
    if (isLoggingOut) return;
    isLoggingOut = true;

    // 通知后端清除会话（keepalive 确保请求不被浏览器在页面跳转时取消）
    var token = localStorage.getItem(TOKEN_KEY);
    if (token) {
        try {
            await fetch('/api/logout', {
                method: 'POST',
                headers: { 'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json' },
                body: '{}',
                keepalive: true
            });
        } catch (e) { /* 忽略网络错误 */ }
    }

    clearAuthStorage();
    if (activityCheckTimer) {
        clearInterval(activityCheckTimer);
        activityCheckTimer = null;
    }
    if (reason) {
        showAlertDialog(reason, function() {
            window.location.href = '/login.html';
        });
    } else {
        window.location.href = '/login.html';
    }
}

function startSessionMonitor() {
    bindActivityListeners();
    if (activityCheckTimer) return;
    activityCheckTimer = setInterval(checkSession, CHECK_INTERVAL_MS);
}

function checkSession() {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) return;

    const tokenExpiresAt = parseStoredTimestamp(TOKEN_EXPIRES_KEY);
    if (!tokenExpiresAt || Date.now() > tokenExpiresAt) {
        doLogout('登录已过期，请重新登录');
        return;
    }

    const lastActivity = parseStoredTimestamp(LAST_ACTIVITY_KEY);
    if (lastActivity && Date.now() - lastActivity > SESSION_TIMEOUT_MS) {
        doLogout('会话已超时，请重新登录');
        return;
    }

    if (tokenExpiresAt && tokenExpiresAt - Date.now() < TOKEN_REFRESH_THRESHOLD) {
        tryRefreshToken();
    }
}

async function tryRefreshToken() {
    const now = Date.now();
    if (now - lastRefreshAttempt < TOKEN_REFRESH_MIN_INTERVAL) return;
    lastRefreshAttempt = now;

    try {
        const token = localStorage.getItem(TOKEN_KEY);
        const tokenExpiresAt = parseStoredTimestamp(TOKEN_EXPIRES_KEY);
        const lastActivity = parseStoredTimestamp(LAST_ACTIVITY_KEY);
        if (!token || !tokenExpiresAt || !lastActivity) return;

        const response = await fetch('/api/refresh', {
            method: 'POST',
            headers: {
                'Authorization': 'Bearer ' + token
            }
        });
        if (!response.ok) return;

        const data = await response.json();
        if (localStorage.getItem(TOKEN_KEY) !== token) return;
        if (parseStoredTimestamp(TOKEN_EXPIRES_KEY) !== tokenExpiresAt) return;
        if (parseStoredTimestamp(LAST_ACTIVITY_KEY) !== lastActivity) return;

        if (data.success && data.data && data.data.token) {
            const newToken = data.data.token;
            const newExpiresIn = data.data.expires_in || 3600;
            const newExpiresAt = Date.now() + newExpiresIn * 1000;

            localStorage.setItem(TOKEN_KEY, newToken);
            localStorage.setItem(TOKEN_EXPIRES_KEY, newExpiresAt.toString());
        }
    } catch (error) {
        // Refresh failures are retried by the next scheduled session check.
    }
}

/**
 * Set up automatic logout timer (legacy API kept for existing callers)
 * @param {number} expiresInSeconds
 */
function setupAutoLogout(expiresInSeconds) {
    startSessionMonitor();
}

/**
 * Check if user is currently logged in with a valid token
 * @returns {boolean}
 */
function isLoggedIn() {
    const token = localStorage.getItem(TOKEN_KEY);
    const tokenExpiresAt = parseStoredTimestamp(TOKEN_EXPIRES_KEY);
    let lastActivity = parseStoredTimestamp(LAST_ACTIVITY_KEY);

    if (!token || !tokenExpiresAt) {
        if (token) {
            doLogout();
        }
        return false;
    }

    if (Date.now() > tokenExpiresAt) {
        doLogout();
        return false;
    }

    if (!lastActivity && tokenExpiresAt) {
        lastActivity = Date.now();
        localStorage.setItem(LAST_ACTIVITY_KEY, lastActivity.toString());
    }

    if (lastActivity && Date.now() - lastActivity > SESSION_TIMEOUT_MS) {
        doLogout();
        return false;
    }

    startSessionMonitor();
    return true;
}

/**
 * Get the current auth token
 * @returns {string|null}
 */
function getAuthToken() {
    return localStorage.getItem(TOKEN_KEY);
}

/**
 * Get current username
 * @returns {string|null}
 */
function getUsername() {
    return localStorage.getItem(USERNAME_KEY);
}

/**
 * Get current user role
 * @returns {string|null} 'admin' or 'user'
 */
function getUserRole() {
    return localStorage.getItem(ROLE_KEY);
}

/**
 * Check if current user is admin
 * @returns {boolean}
 */
function isAdmin() {
    return getUserRole() === 'admin';
}

/**
 * Require authentication — redirect to login if not authenticated
 * @returns {boolean}
 */
function requireAuth() {
    if (!isLoggedIn()) {
        window.location.href = '/login.html';
        return false;
    }
    return true;
}

/**
 * Require admin role — redirect non-admin to dashboard
 * @returns {boolean}
 */
function requireAdmin() {
    if (!requireAuth()) return false;
    if (!isAdmin()) {
        window.location.href = '/holdings.html';
        return false;
    }
    return true;
}

/**
 * Log out the current user
 */
function logout() {
    showConfirmDialog('确定要退出登录吗？', function() {
        doLogout();
    });
}

/**
 * Save authentication data after login
 * @param {string} token - JWT token
 * @param {number} expiresIn - seconds until expiration
 * @param {string} username - username
 * @param {string} role - user role ('admin' or 'user')
 */
function saveAuth(token, expiresIn, username, role) {
    const tokenExpiresAt = Date.now() + (expiresIn * 1000);
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(TOKEN_EXPIRES_KEY, tokenExpiresAt.toString());
    localStorage.setItem(LAST_ACTIVITY_KEY, Date.now().toString());
    localStorage.setItem(USERNAME_KEY, username);
    localStorage.setItem(ROLE_KEY, role);

    startSessionMonitor();
}
