/**
 * admin-init.js — 后台管理页面初始化
 * 每个后台管理页面都加载此文件。通过 <html data-admin-page="..."> 确定当前页。
 *
 * 注：flatpickr 日期选择器已迁移至 filter-components.js 的 createDatePicker()，
 *     各页面在自己的 init*Page() 中自行调用。
 */

// ==================== 日期规范化 ====================

function normalizeDateInput(datestr) {
    if (!datestr || typeof datestr !== 'string') return null;
    var trimmed = datestr.trim();
    if (/^\d{1,2}$/.test(trimmed)) {
        var now = new Date();
        return now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(parseInt(trimmed)).padStart(2, '0');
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

// ==================== 页面初始化 ====================

function initPageSpecific() {
    switch (CURRENT_PAGE) {
        case 'admin':
            if (typeof loadAllScriptStatuses === 'function') loadAllScriptStatuses();
            if (typeof initDataCheckPage === 'function') initDataCheckPage();
            break;
        case 'users':
            if (typeof loadUsers === 'function') loadUsers();
            break;
        case 'trades':
            if (typeof initTradesPage === 'function') initTradesPage();
            break;
        case 'codes':
            if (typeof initAssetCodesPage === 'function') initAssetCodesPage();
            break;
        case 'netvalue':
            if (typeof initNavPage === 'function') initNavPage();
            break;
        case 'allocations':
            if (typeof initBindingsPage === 'function') initBindingsPage();
            break;
        case 'capital':
            if (typeof initCapitalFlowsPage === 'function') initCapitalFlowsPage();
            break;
        case 'accounts':
            if (typeof loadAssetAccounts === 'function') loadAssetAccounts();
            break;
    }
}

async function initializeAdminPage() {
    // 初始化 API 基地址（确保与其他页面一致的 fetch 行为）
    if (typeof detectApiBaseUrl === 'function') {
        await detectApiBaseUrl();
    }

    // 立即启动页面专属初始化
    try {
        initPageSpecific();
    } catch (e) {
        console.error('initPageSpecific error:', e);
    }

    // 后台加载共享依赖
    if (window._adminCoreInit) {
        window._adminCoreInit().catch(function(e) {
            console.error('_adminCoreInit error:', e);
        });
    }
}

initializeAdminPage();
