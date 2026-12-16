/**
 * admin-shared.js — 所有后台管理页面共享的工具函数、导航栏 Tab 高亮、Modal 管理
 * 每个 admin 页面在 auth.js 和 api.js 之后加载此文件
 */

// ==================== 页面标识 ====================
const CURRENT_PAGE = document.documentElement.dataset.adminPage || 'admin';

// ==================== Tab 栏高亮 ====================
function highlightCurrentTab() {
    const tabBar = document.getElementById('adminTabBar');
    if (!tabBar) return;
    const buttons = tabBar.querySelectorAll('.tab-btn');
    buttons.forEach(function(btn) {
        if (btn.dataset.page === CURRENT_PAGE) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
}

// ==================== 通用工具函数 ====================

/**
 * HTML 转义，防止 XSS
 */
function escapeHtml(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/**
 * 填充 datalist 元素
 */
function fillDatalist(listId, values) {
    const datalist = document.getElementById(listId);
    if (!datalist) return;
    datalist.innerHTML = '';
    (Array.isArray(values) ? values : []).forEach(function(value) {
        const option = document.createElement('option');
        option.value = value;
        datalist.appendChild(option);
    });
}

/**
 * 根据代码查找资产信息
 */
function getAssetInfo(code) {
    if (!Array.isArray(assetCodesCache)) return undefined;
    return assetCodesCache.find(function(a) { return a.代码 === code; });
}

/**
 * 根据名称查找唯一资产信息
 */
function getUniqueAssetInfoByName(name) {
    if (!Array.isArray(assetCodesCache)) return null;
    const matches = assetCodesCache.filter(function(a) { return a.名称 === name; });
    const uniqueCodes = [];
    matches.forEach(function(a) {
        if (uniqueCodes.indexOf(a.代码) === -1) uniqueCodes.push(a.代码);
    });
    return uniqueCodes.length === 1 ? matches[0] : null;
}

// ==================== 代码-名称双向绑定 ====================

function setCodeNameLock(codeInput, nameInput, lockTarget) {
    codeInput.disabled = false;
    nameInput.disabled = false;
    codeInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
    nameInput.classList.remove('bg-gray-100', 'cursor-not-allowed');

    if (lockTarget === 'code') {
        codeInput.disabled = true;
        codeInput.classList.add('bg-gray-100', 'cursor-not-allowed');
    } else if (lockTarget === 'name') {
        nameInput.disabled = true;
        nameInput.classList.add('bg-gray-100', 'cursor-not-allowed');
    }
}

function setupCodeNameBinding(codeId, nameId, currencyId) {
    const codeInput = document.getElementById(codeId);
    const nameInput = document.getElementById(nameId);
    const currencyInput = currencyId ? document.getElementById(currencyId) : null;
    if (!codeInput || !nameInput) return;

    codeInput.addEventListener('change', function() {
        const codeValue = codeInput.value.trim();
        if (!codeValue) {
            nameInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
            return;
        }

        const asset = getAssetInfo(codeValue);
        if (asset) {
            nameInput.value = asset.名称 || '';
            if (currencyInput) currencyInput.value = asset.币种 || '';
            setCodeNameLock(codeInput, nameInput, 'name');
        } else {
            nameInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
        }

        if (!asset && currencyId && typeof showAddAssetCodePrompt === 'function') {
            showAddAssetCodePrompt(codeValue, codeInput, nameInput, currencyInput);
        }
    });

    nameInput.addEventListener('change', function() {
        const nameValue = nameInput.value.trim();
        if (!nameValue) {
            codeInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
            return;
        }

        const matches = (assetCodesCache || []).filter(function(a) { return a.名称 === nameValue; });
        const uniqueCodes = [];
        matches.forEach(function(a) {
            if (uniqueCodes.indexOf(a.代码) === -1) uniqueCodes.push(a.代码);
        });
        if (uniqueCodes.length === 1) {
            const asset = matches[0];
            codeInput.value = uniqueCodes[0];
            if (currencyInput) currencyInput.value = asset.币种 || '';
            setCodeNameLock(codeInput, nameInput, 'code');
        } else {
            codeInput.value = '';
            if (currencyInput) currencyInput.value = '';
            setCodeNameLock(codeInput, nameInput);
        }
    });

    [codeInput, nameInput].forEach(function(input) {
        input.addEventListener('input', function() {
            if (!codeInput.value.trim() || !nameInput.value.trim()) {
                setCodeNameLock(codeInput, nameInput);
            }
        });
    });
}

// ==================== 资产代码不存在提示 Modal ====================

let pendingAssetCodePrompt = null;

function showAddAssetCodePrompt(codeValue, codeInput, nameInput, currencyInput) {
    pendingAssetCodePrompt = { codeValue: codeValue, codeInput: codeInput, nameInput: nameInput, currencyInput: currencyInput };
    const modal = document.getElementById('assetCodePromptModal');
    if (modal) {
        document.getElementById('assetCodePromptMessage').textContent = '代码 "' + codeValue + '" 在资产代码映射表中不存在，是否添加？';
        modal.classList.remove('hidden');
    }
}

function hideAssetCodePromptModal() {
    const modal = document.getElementById('assetCodePromptModal');
    if (modal) modal.classList.add('hidden');
    pendingAssetCodePrompt = null;
}

function initAssetCodePromptModal() {
    const cancelBtn = document.getElementById('cancelAssetCodePromptBtn');
    const confirmBtn = document.getElementById('confirmAssetCodePromptBtn');
    if (!cancelBtn || !confirmBtn) return;

    cancelBtn.addEventListener('click', hideAssetCodePromptModal);

    confirmBtn.addEventListener('click', function() {
        if (!pendingAssetCodePrompt) return;
        const codeValue = pendingAssetCodePrompt.codeValue;
        hideAssetCodePromptModal();
        if (typeof showAssetCodeModal === 'function') {
            showAssetCodeModal('create', codeValue);
        }
    });
}

// ==================== 通用删除确认 Modal ====================

let _deleteConfirmCallback = null;

function showDeleteConfirm(message, onConfirm) {
    const msgEl = document.getElementById('deleteMessage');
    const modal = document.getElementById('deleteModal');
    if (msgEl) msgEl.textContent = message;
    if (modal) modal.classList.remove('hidden');
    _deleteConfirmCallback = onConfirm;
}

function hideDeleteConfirm() {
    const modal = document.getElementById('deleteModal');
    if (modal) modal.classList.add('hidden');
    _deleteConfirmCallback = null;
}

function initDeleteConfirmModal() {
    const cancelBtn = document.getElementById('cancelDeleteBtn');
    const confirmBtn = document.getElementById('confirmDeleteBtn');
    if (!cancelBtn || !confirmBtn) return;

    cancelBtn.addEventListener('click', hideDeleteConfirm);
    confirmBtn.addEventListener('click', function() {
        if (_deleteConfirmCallback) { _deleteConfirmCallback(); }
        hideDeleteConfirm();
    });
}

// ==================== 认证与用户信息 ====================

function initAdminAuth() {
    requireAdmin();
    const usernameEl = document.getElementById('usernameDisplay');
    if (usernameEl) usernameEl.textContent = getUsername() || '';
    const logoutBtn = document.getElementById('logoutBtn');
    if (logoutBtn) logoutBtn.addEventListener('click', logout);
}

// ==================== 修改自己密码 Modal ====================

function initSelfPasswordModal() {
    const modal = document.getElementById('selfPasswordModal');
    const form = document.getElementById('selfPasswordForm');
    const cancelBtn = document.getElementById('cancelSelfPasswordBtn');
    const errorEl = document.getElementById('selfPasswordFormError');
    const usernameEl = document.getElementById('usernameDisplay');
    if (!modal || !form) return;

    if (usernameEl) {
        usernameEl.style.cursor = 'pointer';
        usernameEl.addEventListener('click', function() {
            modal.classList.remove('hidden');
        });
    }

    if (cancelBtn) {
        cancelBtn.addEventListener('click', function() {
            modal.classList.add('hidden');
            form.reset();
            if (errorEl) errorEl.classList.add('hidden');
        });
    }

    if (form) {
        form.addEventListener('submit', async function(e) {
            e.preventDefault();
            const newPassword = document.getElementById('selfNewPassword').value;
            if (!newPassword || newPassword.length < 8) {
                if (errorEl) { errorEl.textContent = '密码长度至少为8位'; errorEl.classList.remove('hidden'); }
                return;
            }
            try {
                const res = await changeSelfPassword(newPassword);
                if (res.success) {
                    alert('密码修改成功');
                    modal.classList.add('hidden');
                    form.reset();
                    if (errorEl) errorEl.classList.add('hidden');
                } else {
                    if (errorEl) { errorEl.textContent = res.message || '密码修改失败'; errorEl.classList.remove('hidden'); }
                }
            } catch (err) {
                if (errorEl) { errorEl.textContent = '请求失败，请稍后重试'; errorEl.classList.remove('hidden'); }
            }
        });
    }

    // 切换密码可见性
    modal.querySelectorAll('.toggle-password').forEach(function(btn) {
        btn.addEventListener('click', function() {
            const targetId = this.dataset.target;
            const input = document.getElementById(targetId);
            if (input) {
                input.type = input.type === 'password' ? 'text' : 'password';
            }
        });
    });
}

// ==================== Shell 初始化（在所有页面的 DOM 就绪后调用） ====================
function initAdminShell() {
    highlightCurrentTab();
    initAdminAuth();
    initSelfPasswordModal();
    initAssetCodePromptModal();
    initDeleteConfirmModal();
}
