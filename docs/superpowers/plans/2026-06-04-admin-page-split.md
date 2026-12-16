# Admin 页面拆分实现计划

> **For agentic workers:** 按任务顺序执行，每步使用 checkbox (`- [ ]`) 跟踪进度。

**目标：** 将 admin.html 拆分为 7 个独立 HTML 页面，每个页面顶部共享导航栏和 Tab 栏，只加载自己需要的 JS。

**架构：** 创建共享的 `admin-shared.js` 提取公共逻辑（导航渲染、Tab 栏、工具函数），改造 `admin-init.js` 支持页面参数化初始化。每个功能页面是完整 HTML 文件，包含共享壳 + 专属内容和 Modal。

**技术栈：** 原生 HTML/JS + Tailwind CSS CDN，FastAPI 静态文件服务

---

### 文件结构总览

| 文件 | 操作 | 职责 |
|------|------|------|
| `frontend/admin.html` | 修改 | 系统运维页（数据导出+脚本+用户管理） |
| `frontend/admin-trades.html` | 新建 | 交易记录管理 |
| `frontend/admin-asset-codes.html` | 新建 | 资产代码映射管理 |
| `frontend/admin-nav.html` | 新建 | 净值数据管理 |
| `frontend/admin-bindings.html` | 新建 | 账户计算比例设置 |
| `frontend/admin-capital-flows.html` | 新建 | 资金流水管理 |
| `frontend/admin-data-check.html` | 新建 | 数据一致性检查 |
| `frontend/static/js/admin-shared.js` | 新建 | 共享工具函数（从 admin.js 提取） |
| `frontend/static/js/admin.js` | 修改 | 移除共享函数（已迁至 admin-shared.js），精简为各页面共用入口 |
| `frontend/static/js/admin-init.js` | 修改 | 参数化初始化，支持 currentPage |

---

### Task 1: 创建 admin-shared.js — 提取共享工具函数和导航渲染

**文件：**
- Create: `frontend/static/js/admin-shared.js`
- Modify: `frontend/static/js/admin.js`

- [ ] **Step 1: 创建 admin-shared.js，提取导航和 Tab 栏渲染逻辑**

将以下共享功能从 `admin.js` 提取到新文件 `admin-shared.js`：

```javascript
/**
 * admin-shared.js — 所有后台管理页面共享的工具函数、导航栏、Tab 栏
 * 每个 admin 页面最先加载此文件（在 auth.js 和 api.js 之后）
 */

// ==================== 页面标识 ====================
const CURRENT_PAGE = document.documentElement.dataset.adminPage || 'admin';

// ==================== 导航栏渲染 ====================
function renderAdminShell() {
    // 已由 HTML 静态定义，此函数用于后续可能的动态渲染
    // 当前主要职责：高亮当前页 Tab
    highlightCurrentTab();
}

function highlightCurrentTab() {
    const tabBar = document.getElementById('adminTabBar');
    if (!tabBar) return;
    const buttons = tabBar.querySelectorAll('.tab-btn');
    buttons.forEach(function(btn) {
        const page = btn.dataset.page;
        if (page === CURRENT_PAGE) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
}

// ==================== 通用工具函数 ====================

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
    return assetCodesCache.find(function(a) { return a.代码 === code; });
}

/**
 * 根据名称查找唯一资产信息
 */
function getUniqueAssetInfoByName(name) {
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

        if (!asset && currencyId) {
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

        const matches = assetCodesCache.filter(function(a) { return a.名称 === nameValue; });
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

// ==================== 登录状态、用户信息、登出 ====================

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
    if (!modal || !form) return;

    document.getElementById('usernameDisplay').addEventListener('click', function() {
        modal.classList.remove('hidden');
    });

    if (cancelBtn) {
        cancelBtn.addEventListener('click', function() {
            modal.classList.add('hidden');
            form.reset();
            if (errorEl) errorEl.classList.add('hidden');
        });
    }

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
```

- [ ] **Step 2: 精简 admin.js — 只保留交易候选项加载和账户-持有人绑定**

`admin.js` 移除已经提取到 `admin-shared.js` 的函数，只保留页面必需的部分：

```javascript
/**
 * admin.js — 后台管理共享入口
 * 负责：认证检查、交易候选项加载、账户-持有人绑定、全局状态
 */

initAdminAuth();
initSelfPasswordModal();
initAssetCodePromptModal();
initDeleteConfirmModal();

// ==================== 全局状态 ====================
let assetCodesCache = [];

// ==================== 交易候选项缓存 ====================
let tradeOptionsCache = { accounts: [], holders: [], codes: [], names: [], code_name_map: [], asset_codes: [] };

async function loadTradeOptions() {
    try {
        const res = await getTradeOptions();
        if (res.success) {
            tradeOptionsCache = res.data || {};
            assetCodesCache = tradeOptionsCache.asset_codes || [];
            fillDatalist('tradeAccountList', tradeOptionsCache.accounts || []);
            fillDatalist('tradeHolderList', tradeOptionsCache.holders || []);
            fillDatalist('tradeCodeList', tradeOptionsCache.codes || []);
            fillDatalist('tradeNameList', tradeOptionsCache.names || []);
        }
    } catch (e) {
        console.error('加载交易候选项失败:', e);
    }
}

// ==================== 账户-持有人联动 ====================

function setupAccountHolderBinding() {
    const accountInput = document.getElementById('tradeAccount');
    const holderInput = document.getElementById('tradeHolder');
    const portfolioTypeSelect = document.getElementById('tradePortfolioType');
    if (!accountInput || !holderInput) return;

    async function filterHolders() {
        const accountValue = accountInput.value.trim();
        const portfolioType = portfolioTypeSelect ? portfolioTypeSelect.value : '';

        if (!accountValue) {
            fillDatalist('tradeHolderList', tradeOptionsCache.holders || []);
            return;
        }

        try {
            const res = await getHoldersByAccount(accountValue, portfolioType);
            if (res.success && res.data && res.data.holders) {
                const holders = res.data.holders;
                fillDatalist('tradeHolderList', holders);
                if (holders.length === 1) {
                    holderInput.value = holders[0];
                } else if (!holders.includes(holderInput.value.trim())) {
                    holderInput.value = '';
                }
            }
        } catch (e) {
            console.error('获取持有人列表失败:', e);
        }
    }

    accountInput.addEventListener('change', filterHolders);
    accountInput.addEventListener('focus', function() { this.select(); });
    if (portfolioTypeSelect) {
        portfolioTypeSelect.addEventListener('change', filterHolders);
    }
}

// ==================== 页面初始化 ====================
// 由 admin-init.js 在 flatpickr 挂载后调用
window._adminCoreInit = async function() {
    await loadTradeOptions();
};
```

- [ ] **Step 3: 提交**

```bash
git add frontend/static/js/admin-shared.js frontend/static/js/admin.js
git commit -m "refactor: 提取 admin-shared.js，精简 admin.js 为共享入口"
```

---

### Task 2: 改造 admin-init.js — 支持多页面参数化初始化

**文件：**
- Modify: `frontend/static/js/admin-init.js`

- [ ] **Step 1: 重写 admin-init.js 为页面感知的初始化**

```javascript
/**
 * admin-init.js — 后台管理页面初始化
 * 每个后台管理页面都加载此文件。通过 <html data-admin-page="..."> 确定当前页。
 */

// ==================== Flatpickr 挂载（仅挂载当前页存在的元素） ====================
const fpConfig = {
    dateFormat: 'Y-m-d',
    locale: 'zh',
    allowInput: true,
    parseDate: function(datestr) {
        var normalized = normalizeDateInput(datestr);
        if (!normalized) return null;
        var parts = normalized.split('-');
        if (parts.length === 3) {
            return new Date(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2]));
        }
        return null;
    }
};

// 各页面需要的 flatpickr 元素选择器列表
const PAGE_FP_SELECTORS = {
    'admin':            ['#filterStartDate', '#filterEndDate', '#tradeDate', '#bindingStartDate', '#bindingEndDate', '#navFilterDateStart', '#navFilterDateEnd', '#navFormDate'],
    'trades':           ['#filterStartDate', '#filterEndDate', '#tradeDate'],
    'asset-codes':      [],
    'nav':              ['#navFilterDateStart', '#navFilterDateEnd', '#navFormDate'],
    'bindings':         ['#bindingStartDate', '#bindingEndDate'],
    'capital-flows':    ['#cfFilterDateStart', '#cfFilterDateEnd', '#cfFormDate'],
    'data-check':       [],
};

function initFlatpickr() {
    const selectors = PAGE_FP_SELECTORS[CURRENT_PAGE] || [];
    selectors.forEach(function(sel) {
        const el = document.querySelector(sel);
        if (el) flatpickr(el, fpConfig);
    });
}

// ==================== 页面初始化 ====================

/**
 * 日期字符串规范化 ("2024.1.5" → "2024-01-05")
 */
function normalizeDateInput(datestr) {
    if (!datestr || typeof datestr !== 'string') return null;
    var trimmed = datestr.trim();
    if (/^\d{1,2}$/.test(trimmed)) {
        var now = new Date();
        var year = now.getFullYear();
        var month = now.getMonth() + 1;
        return year + '-' + String(month).padStart(2, '0') + '-' + String(parseInt(trimmed)).padStart(2, '0');
    }
    if (/^\d{1,2}\/\d{1,2}$/.test(trimmed)) {
        var parts = trimmed.split('/');
        var now = new Date();
        return now.getFullYear() + '-' + String(parseInt(parts[0])).padStart(2, '0') + '-' + String(parseInt(parts[1])).padStart(2, '0');
    }
    var replaced = trimmed.replace(/\./g, '-').replace(/\//g, '-').replace(/\s+/g, '');
    if (/^\d{4}-\d{1,2}-\d{1,2}$/.test(replaced)) {
        var parts = replaced.split('-');
        return parts[0] + '-' + String(parseInt(parts[1])).padStart(2, '0') + '-' + String(parseInt(parts[2])).padStart(2, '0');
    }
    return null;
}

async function initializeAdminPage() {
    initFlatpickr();

    // 先初始化核心共享功能（交易候选项等）
    if (window._adminCoreInit) {
        await window._adminCoreInit();
    }

    // 根据当前页调用专属初始化
    switch (CURRENT_PAGE) {
        case 'admin':
            // 系统运维页：加载用户列表、脚本状态、交易记录
            if (typeof loadUsers === 'function') loadUsers();
            if (typeof loadTrades === 'function') loadTrades();
            if (typeof loadAllScriptStatuses === 'function') loadAllScriptStatuses();
            break;
        case 'trades':
            if (typeof initTradesPage === 'function') initTradesPage();
            break;
        case 'asset-codes':
            if (typeof initAssetCodesPage === 'function') initAssetCodesPage();
            break;
        case 'nav':
            if (typeof initNavPage === 'function') initNavPage();
            break;
        case 'bindings':
            if (typeof initBindingsPage === 'function') initBindingsPage();
            break;
        case 'capital-flows':
            if (typeof initCapitalFlowsPage === 'function') initCapitalFlowsPage();
            break;
        case 'data-check':
            if (typeof initDataCheckPage === 'function') initDataCheckPage();
            break;
    }
}

initializeAdminPage();
```

- [ ] **Step 2: 提交**

```bash
git add frontend/static/js/admin-init.js
git commit -m "refactor: admin-init.js 改为页面感知的参数化初始化"
```

---

### Task 3: 创建共享 HTML Shell 模板 — Tab 栏

**说明：** 每个页面的 Tab 栏结构相同，只是当前页高亮不同。不创建单独的模板文件，而是在每个 HTML 中直接写入 Tab 栏，通过 `<html data-admin-page="...">` + `admin-shared.js` 的 `highlightCurrentTab()` 自动高亮。

Tab 栏 HTML 片段（每个页面在导航栏下方放置）：

```html
<!-- ========== Tab 导航 ========== -->
<div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
    <div class="flex border-b border-gray-200 overflow-x-auto" id="adminTabBar">
        <a href="/admin.html" class="tab-btn" data-page="admin"><i class="fa fa-cog mr-2"></i>系统运维</a>
        <a href="/admin-trades.html" class="tab-btn" data-page="trades"><i class="fa fa-exchange mr-2"></i>交易记录</a>
        <a href="/admin-asset-codes.html" class="tab-btn" data-page="asset-codes"><i class="fa fa-tags mr-2"></i>资产映射</a>
        <a href="/admin-nav.html" class="tab-btn" data-page="nav"><i class="fa fa-line-chart mr-2"></i>净值管理</a>
        <a href="/admin-bindings.html" class="tab-btn" data-page="bindings"><i class="fa fa-percent mr-2"></i>账户比例</a>
        <a href="/admin-capital-flows.html" class="tab-btn" data-page="capital-flows"><i class="fa fa-money mr-2"></i>资金管理</a>
        <a href="/admin-data-check.html" class="tab-btn" data-page="data-check"><i class="fa fa-check-square mr-2"></i>数据检查</a>
    </div>
</div>
```

---

### Task 4: 修改 admin.html — 只保留系统运维

**文件：**
- Modify: `frontend/admin.html`

- [ ] **Step 1: 精简 admin.html**

对 `admin.html` 做以下修改：

1. `<html lang="zh-CN">` → `<html lang="zh-CN" data-admin-page="admin">`
2. 删除 6 个 Tab 内容区（`#tab-trades`, `#tab-asset-codes`, `#tab-nav`, `#tab-bindings`, `#tab-capital-flows`, `#tab-data-check`）
3. 删除不再需要的 Modal：交易记录 Modal、资产代码 Modal、净值 Modal、比例组 Modal、资金流水 Modal、数据检查相关 Modal
4. 将原有 JS Tab 按钮改为 `<a>` 链接（使用 Task 3 的 Tab 栏模板）
5. 保留的 Modal：用户 Modal、密码 Modal、删除确认 Modal、登录日志详情 Modal、资产代码提示 Modal
6. 底部 `<script>` 引入调整：

```html
<script src="/static/js/auth.js"></script>
<script src="/static/js/api.js"></script>
<script src="/static/js/admin-shared.js"></script>
<script src="/static/js/admin.js"></script>
<script src="/static/js/admin-users.js"></script>
<script src="/static/js/admin-scripts.js"></script>
<script src="/static/js/admin-init.js"></script>
```

7. 移除不再需要的 datalist 元素（`#tradeAccountList`, `#tradeHolderList`, `#tradeCodeList`, `#tradeNameList` — 这些只在交易页面需要）

- [ ] **Step 2: 提交**

```bash
git add frontend/admin.html
git commit -m "refactor: admin.html 精简为系统运维页"
```

---

### Task 5: 创建 admin-trades.html — 交易记录管理页

**文件：**
- Create: `frontend/admin-trades.html`

- [ ] **Step 1: 改造 admin-trades.js 入口函数**

在 `admin-trades.js` 末尾添加页面入口函数：

```javascript
// 页面入口
function initTradesPage() {
    setupAccountHolderBinding();
    setupCodeNameBinding('tradeCode', 'tradeName', 'tradeCurrency');
    loadTrades();
}
```

同时将 `admin-trades.js` 中的 `setupCodeNameBinding('tradeCode', 'tradeName', 'tradeCurrency');` 调用移到 `initTradesPage()` 中（如果原本在文件顶层调用的话）。

- [ ] **Step 2: 创建 admin-trades.html**

从 `admin.html` 复制完整结构，但：
- `<html data-admin-page="trades">`
- `<title>交易记录管理 - 后台管理</title>`
- 只保留交易记录 Tab 的内容区（含筛选表单、表格、分页、交易 Modal、重复确认 Modal）
- 使用 Task 3 的 Tab 栏模板
- 引入 JS：

```html
<script src="/static/js/auth.js"></script>
<script src="/static/js/api.js"></script>
<script src="/static/js/admin-shared.js"></script>
<script src="/static/js/admin.js"></script>
<script src="/static/js/admin-trades.js"></script>
<script src="/static/js/admin-init.js"></script>
```

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-trades.html frontend/static/js/admin-trades.js
git commit -m "feat: 新建交易记录管理独立页面"
```

---

### Task 6: 创建 admin-asset-codes.html — 资产映射管理页

**文件：**
- Create: `frontend/admin-asset-codes.html`

- [ ] **Step 1: 改造 admin-asset-codes.js 入口函数**

在 `admin-asset-codes.js` 末尾添加：

```javascript
function initAssetCodesPage() {
    loadAssetCodeFilterOptions();
    loadAssetCodes();
}
```

- [ ] **Step 2: 创建 admin-asset-codes.html**

从 `admin.html` 复制结构，只保留资产映射 Tab 内容（含筛选、表格、Modal、重复确认 Modal）。

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-asset-codes.html frontend/static/js/admin-asset-codes.js
git commit -m "feat: 新建资产代码映射管理独立页面"
```

---

### Task 7: 创建 admin-nav.html — 净值管理页

**文件：**
- Create: `frontend/admin-nav.html`

- [ ] **Step 1: 改造 admin-nav.js 入口函数**

在 `admin-nav.js` 末尾添加：

```javascript
function initNavPage() {
    loadNavOptions();
    loadNavMaxDates();
    loadNavData();
}
```

- [ ] **Step 2: 创建 admin-nav.html**

只保留净值管理 Tab 内容（含筛选、表格、Modal、分页）。

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-nav.html frontend/static/js/admin-nav.js
git commit -m "feat: 新建净值管理独立页面"
```

---

### Task 8: 创建 admin-bindings.html — 账户比例管理页

**文件：**
- Create: `frontend/admin-bindings.html`

- [ ] **Step 1: 改造 admin-bindings.js 入口函数**

在 `admin-bindings.js` 末尾添加：

```javascript
function initBindingsPage() {
    loadBindingOptions();
    loadBindings();
}
```

- [ ] **Step 2: 创建 admin-bindings.html**

只保留账户比例 Tab 内容（含筛选、表格、Modal）。不需要 flatpickr 时选择器留空即可。

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-bindings.html frontend/static/js/admin-bindings.js
git commit -m "feat: 新建账户比例管理独立页面"
```

---

### Task 9: 创建 admin-capital-flows.html — 资金流水管理页

**文件：**
- Create: `frontend/admin-capital-flows.html`

- [ ] **Step 1: 改造 admin-capital-flows.js 入口函数**

在 `admin-capital-flows.js` 末尾添加：

```javascript
function initCapitalFlowsPage() {
    loadCapitalFlowFilterOptions();
    loadCapitalFlows();
}
```

- [ ] **Step 2: 创建 admin-capital-flows.html**

只保留资金管理 Tab 内容（含筛选、表格、汇总、Modal、分页）。

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-capital-flows.html frontend/static/js/admin-capital-flows.js
git commit -m "feat: 新建资金流水管理独立页面"
```

---

### Task 10: 创建 admin-data-check.html — 数据检查页

**文件：**
- Create: `frontend/admin-data-check.html`

- [ ] **Step 1: 改造 admin-data-check.js 入口函数**

在 `admin-data-check.js` 末尾添加：

```javascript
function initDataCheckPage() {
    // 数据检查页不需要自动初始化，用户点击按钮触发
}
```

- [ ] **Step 2: 创建 admin-data-check.html**

只保留数据检查 Tab 内容（含执行按钮、摘要、差异表）。

- [ ] **Step 3: 提交**

```bash
git add frontend/admin-data-check.html frontend/static/js/admin-data-check.js
git commit -m "feat: 新建数据检查独立页面"
```

---

### Task 11: 验证 — 启动服务器，确认所有页面正常工作

- [ ] **Step 1: 启动后端**

```bash
cd ~/Projects/household-assets && ./backend/venv/bin/python backend/main.py
```

- [ ] **Step 2: 逐个验证 7 个页面**

1. `http://localhost:8000/admin.html` — 系统运维页：导出按钮、脚本按钮、用户管理正常
2. `http://localhost:8000/admin-trades.html` — 交易记录：筛选、新增、编辑、删除正常
3. `http://localhost:8000/admin-asset-codes.html` — 资产映射：筛选、CRUD 正常
4. `http://localhost:8000/admin-nav.html` — 净值管理：筛选、CRUD 正常
5. `http://localhost:8000/admin-bindings.html` — 账户比例：CRUD 正常
6. `http://localhost:8000/admin-capital-flows.html` — 资金管理：筛选、CRUD、汇总正常
7. `http://localhost:8000/admin-data-check.html` — 数据检查：执行检查正常

- [ ] **Step 3: 验证 Tab 导航跳转**

在每个页面点击 Tab 栏，确认能正确跳转到对应页面，且当前页 Tab 高亮。

- [ ] **Step 4: 提交（如有修正）**

```bash
git add -A && git commit -m "fix: 页面拆分后的验证与修复"
```
