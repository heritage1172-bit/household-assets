// ==================== 数据检查 ====================

let dataCheckResults = { base_currency: null, rmb: null };

async function loadDataCheck() {
    const overlay = document.getElementById('dataCheckLoadingOverlay');
    const emptyEl = document.getElementById('dataCheckEmptyState');
    const summaryEl = document.getElementById('dataCheckSummary');
    const baseTableEl = document.getElementById('dataCheckBaseTable');
    const rmbTableEl = document.getElementById('dataCheckRmbTable');

    if (overlay) overlay.classList.remove('hidden');
    if (summaryEl) summaryEl.classList.add('hidden');
    if (baseTableEl) baseTableEl.classList.add('hidden');
    if (rmbTableEl) rmbTableEl.classList.add('hidden');
    if (emptyEl) emptyEl.classList.add('hidden');

    try {
        const res = await runDataCheck();
        if (res.success && res.data) {
            dataCheckResults = res.data;
            renderDataCheckResults(res.data);
        } else {
            throw new Error(res.message || '数据检查失败');
        }
    } catch (e) {
        console.error('数据检查失败:', e);
        if (emptyEl) {
            emptyEl.innerHTML = '<p class="text-red-500"><i class="fa fa-exclamation-triangle mr-2"></i>检查失败: ' + escapeHtml(e.message || '未知错误') + '</p>';
            emptyEl.classList.remove('hidden');
        }
    } finally {
        if (overlay) overlay.classList.add('hidden');
    }
}

function renderDataCheckResults(data) {
    const summaryEl = document.getElementById('dataCheckSummary');
    const emptyEl = document.getElementById('dataCheckEmptyState');
    const baseTableEl = document.getElementById('dataCheckBaseTable');
    const rmbTableEl = document.getElementById('dataCheckRmbTable');
    const baseBody = document.getElementById('dataCheckBaseBody');
    const rmbBody = document.getElementById('dataCheckRmbBody');

    const baseTotal = data.base_currency ? data.base_currency.total_checked : 0;
    const baseDisc = data.base_currency ? data.base_currency.discrepancies : 0;
    const rmbTotal = data.rmb ? data.rmb.total_checked : 0;
    const rmbDisc = data.rmb ? data.rmb.discrepancies : 0;

    const hasBaseDisc = baseDisc > 0;
    const hasRmbDisc = rmbDisc > 0;

    // 摘要
    if (summaryEl) {
        summaryEl.classList.remove('hidden');
        summaryEl.innerHTML =
            '<div class="flex flex-wrap gap-4">' +
            '<div class="bg-gray-50 rounded-lg px-4 py-3">' +
            '<span class="text-sm text-gray-500">本币快照表：检查 </span>' +
            '<span class="font-bold text-gray-800">' + baseTotal + '</span>' +
            '<span class="text-sm text-gray-500"> 条，差异 </span>' +
            '<span class="font-bold ' + (hasBaseDisc ? 'text-danger' : 'text-success') + '">' + baseDisc + '</span>' +
            '<span class="text-sm text-gray-500"> 条</span>' +
            '</div>' +
            '<div class="bg-gray-50 rounded-lg px-4 py-3">' +
            '<span class="text-sm text-gray-500">人民币快照表：检查 </span>' +
            '<span class="font-bold text-gray-800">' + rmbTotal + '</span>' +
            '<span class="text-sm text-gray-500"> 条，差异 </span>' +
            '<span class="font-bold ' + (hasRmbDisc ? 'text-danger' : 'text-success') + '">' + rmbDisc + '</span>' +
            '<span class="text-sm text-gray-500"> 条</span>' +
            '</div>' +
            '</div>';
    }

    if (!hasBaseDisc && !hasRmbDisc) {
        if (emptyEl) {
            emptyEl.innerHTML = '<div class="text-center py-8"><i class="fa fa-check-circle text-success text-4xl mb-3"></i><p class="text-gray-600">所有记录累计收益一致，未发现差异</p></div>';
            emptyEl.classList.remove('hidden');
        }
        return;
    }

    if (emptyEl) emptyEl.classList.add('hidden');

    // 本币表差异
    if (hasBaseDisc && baseTableEl) {
        baseTableEl.classList.remove('hidden');
        if (baseBody) {
            baseBody.innerHTML = '';
            (data.base_currency.items || []).forEach(function(r) {
                const diffClass = r.差异 > 0 ? 'text-success' : 'text-danger';
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-gray-50';
                tr.innerHTML =
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.账户) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.持有人) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap font-mono">' + escapeHtml(r.代码) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.名称) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-center whitespace-nowrap">' + r.清仓次数 + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap font-mono">' + formatMoney(r.快照累计收益) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap font-mono">' + formatMoney(r.记录表累计收益) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-right whitespace-nowrap font-mono font-bold ' + diffClass + '">' + formatDiff(r.差异) + '</td>';
                baseBody.appendChild(tr);
            });
        }
    }

    // 人民币表差异
    if (hasRmbDisc && rmbTableEl) {
        rmbTableEl.classList.remove('hidden');
        if (rmbBody) {
            rmbBody.innerHTML = '';
            (data.rmb.items || []).forEach(function(r) {
                const diffClass = r.差异 > 0 ? 'text-success' : 'text-danger';
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-gray-50';
                tr.innerHTML =
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.账户) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.持有人) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap font-mono">' + escapeHtml(r.代码) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.名称) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-center whitespace-nowrap">' + r.清仓次数 + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap font-mono">' + formatMoney(r.快照累计收益) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap font-mono">' + formatMoney(r.记录表累计收益) + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-right whitespace-nowrap font-mono font-bold ' + diffClass + '">' + formatDiff(r.差异) + '</td>';
                rmbBody.appendChild(tr);
            });
        }
    }
}

function formatMoney(val) {
    if (val == null || isNaN(val)) return '--';
    return Number(val).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatDiff(val) {
    if (val == null || isNaN(val)) return '--';
    const prefix = val > 0 ? '+' : '';
    return prefix + Number(val).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function escapeHtml(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

// ==================== 页面入口（独立页面模式） ====================
function initDataCheckPage() {
    if (window._tabInit && window._tabInit['data-check']) {
        return window._tabInit['data-check']();
    }
}

window._tabInit = window._tabInit || {};
window._tabInit['data-check'] = async function initDataCheckTab() {
    document.getElementById('runDataCheckBtn').addEventListener('click', function() {
        loadDataCheck();
    });
};
