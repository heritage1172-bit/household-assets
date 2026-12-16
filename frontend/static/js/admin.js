/**
 * admin.js — 后台管理共享入口
 * 负责：全局状态、交易候选项加载、账户-持有人联动
 * 此文件在 admin-shared.js 之后加载
 */

initAdminShell();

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

    async function filterHolders(autoSelect) {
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
                // 仅在账户变更等场景自动选中/清空持有人；
                // 编辑记录时切换投资类型不应改动持有人（避免把"胡向方"误改成"胡向东"）
                if (autoSelect) {
                    if (holders.length === 1) {
                        holderInput.value = holders[0];
                    } else if (!holders.includes(holderInput.value.trim())) {
                        holderInput.value = '';
                    }
                }
            }
        } catch (e) {
            console.error('获取持有人列表失败:', e);
        }
    }

    accountInput.addEventListener('change', () => filterHolders(true));
    accountInput.addEventListener('focus', function() { this.select(); });
    if (portfolioTypeSelect) {
        portfolioTypeSelect.addEventListener('change', () => filterHolders(false));
    }
}

// ==================== 导出与备份（仅数据管理页） ====================

function exportExcel() {
    const token = localStorage.getItem('authToken');
    const a = document.createElement('a');
    a.href = '/api/admin/export-excel?token=' + encodeURIComponent(token) + '&_=' + Date.now();
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
}

async function downloadDatabaseBackup() {
    const btn = document.getElementById('backupBtn');
    if (!btn) return;
    btn.disabled = true;
    btn.innerHTML = '<i class="fa fa-spinner fa-pulse mr-1"></i>备份中...';
    try {
        const response = await fetchWithErrorHandling('/api/admin/backup', { method: 'GET' });
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'household_assets_backup.sql';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    } catch (e) {
        alert('备份失败: ' + e.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="fa fa-download mr-1"></i>下载备份';
    }
}

function initExportBackupButtons() {
    const excelBtn = document.getElementById('excelExportBtn');
    if (excelBtn) excelBtn.addEventListener('click', exportExcel);
    const backupBtn = document.getElementById('backupBtn');
    if (backupBtn) backupBtn.addEventListener('click', downloadDatabaseBackup);
}

// ==================== 页面初始化入口 ====================
// 由 admin-init.js 在 flatpickr 挂载后调用，确保 DOM 就绪且 flatpickr 已初始化
window._adminCoreInit = async function() {
    await loadTradeOptions();
    initExportBackupButtons();
};
