/**
 * Auth module — JWT handling, auto-logout, role checking
 * Used by all pages for authentication and authorization
 */

let tokenExpirationTimer = null;
const TOKEN_KEY = 'authToken';
const EXPIRES_KEY = 'tokenExpiresAt';
const USERNAME_KEY = 'username';
const ROLE_KEY = 'userRole';

/**
 * Set up automatic logout when token expires
 * @param {number} expiresInSeconds - seconds until token expires
 */
function setupAutoLogout(expiresInSeconds) {
    if (tokenExpirationTimer) {
        window.clearTimeout(tokenExpirationTimer);
        tokenExpirationTimer = null;
    }

    tokenExpirationTimer = window.setTimeout(() => {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(EXPIRES_KEY);
        localStorage.removeItem(USERNAME_KEY);
        localStorage.removeItem(ROLE_KEY);
        if (tokenExpirationTimer) {
            clearTimeout(tokenExpirationTimer);
            tokenExpirationTimer = null;
        }
        window.location.href = '/login.html';
    }, expiresInSeconds * 1000);
}

/**
 * Check if user is currently logged in with a valid token
 * @returns {boolean}
 */
function isLoggedIn() {
    const token = localStorage.getItem(TOKEN_KEY);
    const expiresAt = localStorage.getItem(EXPIRES_KEY);

    if (!token || !expiresAt) {
        return false;
    }

    const now = Date.now();
    if (now > parseInt(expiresAt)) {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(EXPIRES_KEY);
        localStorage.removeItem(USERNAME_KEY);
        localStorage.removeItem(ROLE_KEY);
        return false;
    }

    // Extend timer on activity
    const remainingTime = parseInt(expiresAt) - now;
    setupAutoLogout(remainingTime / 1000);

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
        window.location.href = '/dashboard.html';
        return false;
    }
    return true;
}

/**
 * Log out the current user
 */
function logout() {
    const confirmLogout = confirm('确定要退出登录吗？');
    if (!confirmLogout) return;

    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EXPIRES_KEY);
    localStorage.removeItem(USERNAME_KEY);
    localStorage.removeItem(ROLE_KEY);
    if (tokenExpirationTimer) {
        clearTimeout(tokenExpirationTimer);
        tokenExpirationTimer = null;
    }
    window.location.href = '/login.html';
}

/**
 * Save authentication data after login
 * @param {string} token - JWT token
 * @param {number} expiresIn - seconds until expiration
 * @param {string} username - username
 * @param {string} role - user role ('admin' or 'user')
 */
function saveAuth(token, expiresIn, username, role) {
    const expiresAt = Date.now() + (expiresIn * 1000);
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(EXPIRES_KEY, expiresAt.toString());
    localStorage.setItem(USERNAME_KEY, username);
    localStorage.setItem(ROLE_KEY, role);
    setupAutoLogout(expiresIn);
}
