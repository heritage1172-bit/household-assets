// ==================== 账户管理 ====================
async function loadAssetAccounts() {
    document.getElementById('accountLoading').classList.remove('hidden');
    document.getElementById('accountTableContainer').classList.add('hidden');
    try {
        const result = await getAssetAccounts();
        if (!result.success) throw new Error(result.message || '加载失败');
        renderAssetAccounts(result.data || []);
    } catch (error) {
        showAlertDialog('加载账户列表失败: ' + (error.message || '未知错误'));
    } finally {
        document.getElementById('accountLoading').classList.add('hidden');
        document.getElementById('accountTableContainer').classList.remove('hidden');
    }
}

function renderAssetAccounts(accounts) {
    const tbody = document.getElementById('accountTableBody');
    const emptyState = document.getElementById('accountEmptyState');
    tbody.innerHTML = '';
    if (!accounts.length) {
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    accounts.forEach(function(account) {
        const isOverseas = Boolean(account['是否境外']);
        const tr = document.createElement('tr');
        if (isOverseas) tr.className = 'bg-blue-50';

        const accountCell = document.createElement('td');
        accountCell.className = 'px-3 py-2 text-sm ' + (isOverseas ? 'font-semibold text-blue-700' : 'text-gray-900');
        accountCell.textContent = account['账户'] || '';

        const holderCell = document.createElement('td');
        holderCell.className = 'px-3 py-2 text-sm text-gray-600';
        holderCell.textContent = account['持有人'] || '';

        const typeCell = document.createElement('td');
        typeCell.className = 'px-3 py-2 text-sm text-gray-600';
        typeCell.textContent = account['类型'] || '';

        const overseasCell = document.createElement('td');
        overseasCell.className = 'px-3 py-2 text-sm';
        const overseasBadge = document.createElement('span');
        overseasBadge.className = isOverseas
            ? 'inline-flex items-center px-2 py-1 rounded text-xs font-semibold bg-blue-100 text-blue-800'
            : 'inline-flex items-center px-2 py-1 rounded text-xs bg-gray-100 text-gray-600';
        if (isOverseas) {
            const overseasIcon = document.createElement('i');
            overseasIcon.className = 'fa fa-globe mr-1';
            overseasBadge.appendChild(overseasIcon);
        }
        overseasBadge.appendChild(document.createTextNode(isOverseas ? '境外' : '境内'));
        overseasCell.appendChild(overseasBadge);

        const activeCell = document.createElement('td');
        activeCell.className = 'px-3 py-2 text-sm';
        const activeBadge = document.createElement('span');
        activeBadge.className = account['is_active']
            ? 'px-2 py-1 rounded text-xs bg-green-100 text-green-800'
            : 'px-2 py-1 rounded text-xs bg-red-100 text-red-800';
        activeBadge.textContent = account['is_active'] ? '启用' : '停用';
        activeCell.appendChild(activeBadge);

        const actionCell = document.createElement('td');
        actionCell.className = 'px-3 py-2 text-sm whitespace-nowrap';

        const overseasBtn = document.createElement('button');
        overseasBtn.className = 'text-primary hover:underline mr-4';
        overseasBtn.textContent = isOverseas ? '取消境外' : '标记境外';
        overseasBtn.addEventListener('click', function() {
            updateAssetAccountFlag(account, '是否境外', !isOverseas);
        });

        const activeBtn = document.createElement('button');
        activeBtn.className = account['is_active']
            ? 'text-orange-600 hover:underline'
            : 'text-green-600 hover:underline';
        activeBtn.textContent = account['is_active'] ? '停用' : '启用';
        activeBtn.addEventListener('click', function() {
            updateAssetAccountFlag(account, 'is_active', !account['is_active']);
        });

        actionCell.appendChild(overseasBtn);
        actionCell.appendChild(activeBtn);

        tr.appendChild(accountCell);
        tr.appendChild(holderCell);
        tr.appendChild(typeCell);
        tr.appendChild(overseasCell);
        tr.appendChild(activeCell);
        tr.appendChild(actionCell);
        tbody.appendChild(tr);
    });
}

function updateAssetAccountFlag(account, field, nextValue) {
    const label = field === '是否境外'
        ? (nextValue ? '标记为境外账户' : '取消境外标记')
        : (nextValue ? '启用账户' : '停用账户');
    const accountLabel = escapeHtml(account['账户'] || '') + ' / ' + escapeHtml(account['持有人'] || '');
    showConfirmDialog('确定要' + label + '“' + accountLabel + '”吗？', async function() {
        try {
            const payload = {};
            payload[field] = nextValue;
            await updateAssetAccount(account.id, payload);
            loadAssetAccounts();
        } catch (error) {
            showAlertDialog('更新失败: ' + (error.message || '未知错误'));
        }
    });
}
