        // ==================== 账户计算比例管理 ====================
        let bindingDeleteTarget = null;

        function ensureSelectHasOption(selectId, value) {
            if (!value) return;
            var sel = document.getElementById(selectId);
            // 检查当前值是否已正确设置
            if (sel.value === value) return;
            // 检查选项是否存在但未选中
            for (var i = 0; i < sel.options.length; i++) {
                if (sel.options[i].value === value) { sel.value = value; return; }
            }
            // 选项不存在，补一个（绑定记录的账户/持有人可能已清仓，不在 trade options 中）
            var opt = document.createElement('option');
            opt.value = value;
            opt.textContent = value;
            sel.appendChild(opt);
            sel.value = value;
        }

        function createBindingUserRow(username, ratio) {
            const div = document.createElement('div');
            div.className = 'flex items-center gap-2';
            const selectId = 'bindingUserSelect_' + Date.now() + '_' + Math.random().toString(36).substr(2, 5);
            div.innerHTML = `
                <select class="binding-user px-2 py-1 border border-gray-300 rounded text-sm flex-1" data-select-id="${selectId}">
                    <option value="">请选择用户</option>
                </select>
                <input type="number" step="0.1" min="0" max="100" placeholder="比例%" class="binding-ratio px-2 py-1 border border-gray-300 rounded text-sm w-24" value="${typeof ratio === 'number' ? (ratio * 100).toFixed(1) : ''}">
                <span class="text-xs text-gray-500">%</span>
                <button type="button" class="remove-binding-user text-danger px-1">&times;</button>
            `;
            div.querySelector('.remove-binding-user').addEventListener('click', () => { div.remove(); updateBindingRatioSum(); });
            div.querySelector('.binding-ratio').addEventListener('input', updateBindingRatioSum);
            // Populate user options if global user list is available
            if (window._bindingUserList && window._bindingUserList.length) {
                const sel = div.querySelector('.binding-user');
                window._bindingUserList.forEach(u => {
                    const opt = document.createElement('option');
                    opt.value = u.username;
                    opt.textContent = u.username;
                    sel.appendChild(opt);
                });
                if (username) sel.value = username;
            }
            // 如果用户不在列表中（可能已被删除），补一个选项确保显示
            if (username) {
                const sel = div.querySelector('.binding-user');
                if (sel.value !== username) {
                    // 检查选项是否已存在但未选中
                    let found = false;
                    for (let i = 0; i < sel.options.length; i++) {
                        if (sel.options[i].value === username) { sel.value = username; found = true; break; }
                    }
                    if (!found) {
                        const opt = document.createElement('option');
                        opt.value = username;
                        opt.textContent = username;
                        sel.appendChild(opt);
                        sel.value = username;
                    }
                }
            }
            return div;
        }

        function updateBindingRatioSum() {
            let sum = 0;
            document.querySelectorAll('.binding-ratio').forEach(input => {
                const v = parseFloat(input.value);
                if (!isNaN(v)) sum += v;
            });
            const sumEl = document.getElementById('bindingRatioSum');
            sumEl.textContent = '合计: ' + sum.toFixed(1) + '%';
            sumEl.className = 'text-sm font-bold text-gray-600';
        }

        function populateBindingAccountOptions(accounts) {
            const sel = document.getElementById('bindingAccount');
            const currentVal = sel.value;
            sel.innerHTML = '<option value="">请选择账户</option>';
            (accounts || []).forEach(a => {
                const opt = document.createElement('option');
                opt.value = a; opt.textContent = a;
                sel.appendChild(opt);
            });
            if (currentVal && accounts.includes(currentVal)) sel.value = currentVal;
        }

        function populateBindingHolderOptions(holders) {
            const sel = document.getElementById('bindingHolder');
            const currentVal = sel.value;
            sel.innerHTML = '<option value="">请选择持有人</option>';
            (holders || []).forEach(h => {
                const opt = document.createElement('option');
                opt.value = h; opt.textContent = h;
                sel.appendChild(opt);
            });
            if (currentVal && holders.includes(currentVal)) sel.value = currentVal;
        }

        let _bindingAllAccounts = [];
        let _bindingAllHolders = [];
        let _bindingCascadeLock = false;

        async function onBindingAccountChange() {
            if (_bindingCascadeLock) return;
            const account = document.getElementById('bindingAccount').value;
            if (!account) {
                populateBindingHolderOptions(_bindingAllHolders);
                return;
            }
            try {
                const res = await getHoldersByAccount(account);
                if (res.success && res.data) {
                    _bindingCascadeLock = true;
                    populateBindingHolderOptions(res.data.holders || []);
                    _bindingCascadeLock = false;
                }
            } catch (e) { /* ignore */ }
        }

        async function onBindingHolderChange() {
            if (_bindingCascadeLock) return;
            const holder = document.getElementById('bindingHolder').value;
            if (!holder) {
                populateBindingAccountOptions(_bindingAllAccounts);
                return;
            }
            try {
                const res = await getAccountsByHolder(holder);
                if (res.success && res.data) {
                    _bindingCascadeLock = true;
                    populateBindingAccountOptions(res.data.accounts || []);
                    _bindingCascadeLock = false;
                }
            } catch (e) { /* ignore */ }
        }

        async function initBindingDropdowns() {
            try {
                const opts = await getTradeOptions();
                if (opts.success && opts.data) {
                    _bindingAllAccounts = opts.data.accounts || [];
                    _bindingAllHolders = opts.data.holders || [];
                    populateBindingAccountOptions(_bindingAllAccounts);
                    populateBindingHolderOptions(_bindingAllHolders);
                }
            } catch (e) { /* ignore */ }
            try {
                const users = await getUsers();
                if (users.success) {
                    window._bindingUserList = users.data || [];
                }
            } catch (e) { /* ignore */ }
        }

        async function showBindingModal(title, groupData, latestDate) {
            document.getElementById('bindingModalTitle').textContent = title;
            document.getElementById('bindingFormError').classList.add('hidden');
            document.getElementById('bindingUserRows').innerHTML = '';
            document.getElementById('bindingAccount').disabled = false;
            document.getElementById('bindingHolder').disabled = false;
            document.getElementById('bindingStartDate').disabled = false;

            // 默认显示下拉框，隐藏只读文本
            document.getElementById('bindingAccount').classList.remove('hidden');
            document.getElementById('bindingHolder').classList.remove('hidden');
            document.getElementById('bindingAccountReadonly').classList.add('hidden');
            document.getElementById('bindingHolderReadonly').classList.add('hidden');

            // Ensure dropdowns are populated before creating user rows
            await initBindingDropdowns();

            if (groupData) {
                document.getElementById('bindingEditKey').value = groupData._key || '';
                document.getElementById('bindingEndDate').value = groupData.end_date || '';
                if (groupData._key) {
                    // 编辑模式：隐藏下拉框，显示只读文本
                    document.getElementById('bindingAccount').classList.add('hidden');
                    document.getElementById('bindingHolder').classList.add('hidden');
                    document.getElementById('bindingAccountReadonly').classList.remove('hidden');
                    document.getElementById('bindingHolderReadonly').classList.remove('hidden');
                    document.getElementById('bindingAccountReadonly').value = groupData.account || '';
                    document.getElementById('bindingHolderReadonly').value = groupData.holder || '';
                    document.getElementById('bindingStartDate').disabled = true;
                }
                // 编辑时先锁住级联，防止两个 change 事件的 async handler 并发执行
                // 导致 account/holder 下拉框被对方过滤后清空当前值
                _bindingCascadeLock = true;
                document.getElementById('bindingAccount').value = groupData.account || '';
                document.getElementById('bindingHolder').value = groupData.holder || '';
                _bindingCascadeLock = false;
                // 确保已清仓账户/持有人也能在选项中显示并选中
                ensureSelectHasOption('bindingAccount', groupData.account);
                ensureSelectHasOption('bindingHolder', groupData.holder);
                document.getElementById('bindingStartDate').value = groupData.start_date || '';
                if (groupData.bindings) {
                    groupData.bindings.forEach(b => {
                        document.getElementById('bindingUserRows').appendChild(
                            createBindingUserRow(b.username, b.ratio)
                        );
                    });
                }
                // 同步 flatpickr 日期
                if (groupData.start_date) {
                    var startPicker = document.getElementById('bindingStartDate')._flatpickr;
                    if (startPicker) startPicker.setDate(groupData.start_date, false);
                }
            } else {
                document.getElementById('bindingEditKey').value = '';
                document.getElementById('bindingAccount').value = '';
                document.getElementById('bindingHolder').value = '';
                document.getElementById('bindingUserRows').appendChild(createBindingUserRow('', ''));
                document.getElementById('bindingUserRows').appendChild(createBindingUserRow('', ''));

                // 新组：开始日期默认最新交易日，失效日期清空
                var startPicker = document.getElementById('bindingStartDate')._flatpickr;
                var endPicker = document.getElementById('bindingEndDate')._flatpickr;
                var defaultDate = latestDate || '';
                if (startPicker) startPicker.setDate(defaultDate, false);
                if (endPicker) endPicker.clear();
            }
            updateBindingRatioSum();
            document.getElementById('bindingModal').classList.remove('hidden');
        }

        function hideBindingModal() { document.getElementById('bindingModal').classList.add('hidden'); }

        async function loadBindings() {
            document.getElementById('bindingLoadingState').classList.remove('hidden');
            document.getElementById('bindingTableContainer').classList.add('hidden');
            try {
                const data = await getBindings();
                if (data.success) { renderBindings(data.data || []); }
                else { throw new Error(data.message || '加载失败'); }
            } catch (e) {
                alert('加载比例设置失败: ' + e.message);
            } finally {
                document.getElementById('bindingLoadingState').classList.add('hidden');
                document.getElementById('bindingTableContainer').classList.remove('hidden');
            }
        }

        function groupBindingsByKey(bindings) {
            const groups = {};
            bindings.forEach(b => {
                const key = `${b.account}|${b.holder}|${b.start_date}|${b.end_date || ''}`;
                if (!groups[key]) {
                    groups[key] = { account: b.account, holder: b.holder, start_date: b.start_date, end_date: b.end_date || '', bindings: [], _key: key };
                }
                groups[key].bindings.push({ username: b.username, ratio: b.ratio });
            });
            return Object.values(groups).sort((a, b) => a.account.localeCompare(b.account) || a.holder.localeCompare(b.holder));
        }

        function renderBindings(bindings) {
            const tbody = document.getElementById('bindingTableBody');
            tbody.innerHTML = '';
            const groups = groupBindingsByKey(bindings);
            if (!groups.length) { document.getElementById('bindingEmptyState').classList.remove('hidden'); return; }
            document.getElementById('bindingEmptyState').classList.add('hidden');
            groups.forEach(g => {
                const tr = document.createElement('tr');
                const ratioSummary = g.bindings.map(b => `${b.username}: ${(b.ratio * 100).toFixed(1)}%`).join(', ');
                tr.innerHTML = `
                    <td class="px-3 py-2 text-sm text-gray-900">${g.account}</td>
                    <td class="px-3 py-2 text-sm text-gray-900">${g.holder}</td>
                    <td class="px-3 py-2 text-sm text-gray-700">${g.start_date}</td>
                    <td class="px-3 py-2 text-sm text-gray-700">${g.end_date || '至今'}</td>
                    <td class="px-3 py-2 text-sm text-gray-700 max-w-xs truncate" title="${ratioSummary}">${ratioSummary}</td>
                    <td class="px-3 py-2 text-sm">
                        <button class="edit-binding-btn text-primary hover:underline mr-3" data-key="${g._key}">编辑</button>
                        <button class="delete-binding-btn text-danger hover:underline" data-key="${g._key}">删除</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
            tbody.querySelectorAll('.edit-binding-btn').forEach(btn => {
                btn.addEventListener('click', () => {
                    const key = btn.dataset.key;
                    const group = groups.find(g => g._key === key);
                    if (group) showBindingModal('编辑比例组', group);
                });
            });
            tbody.querySelectorAll('.delete-binding-btn').forEach(btn => {
                btn.addEventListener('click', () => showDeleteBindingConfirm(btn.dataset.key));
            });
        }

        function showDeleteBindingConfirm(key) {
            bindingDeleteTarget = key;
            showDeleteConfirm('确定要删除该比例组吗？组内所有用户的绑定将一并删除。', async function() {
                if (!bindingDeleteTarget) return;
                const parts = bindingDeleteTarget.split('|');
                const account = parts[0], holder = parts[1], startDate = parts[2];
                try {
                    await deleteBindingGroup(account, holder, startDate);
                    bindingDeleteTarget = null;
                    loadBindings();
                } catch (e) { alert('删除失败: ' + e.message); }
            });
        }

        // ==================== 页面入口（独立页面模式） ====================
        function initBindingsPage() {
            if (window._tabInit && window._tabInit['bindings']) {
                return window._tabInit['bindings']();
            }
        }

        window._tabInit = window._tabInit || {};
        window._tabInit['bindings'] = async function initBindingsTab() {
            loadBindings();

            // 获取最新交易日期，设置为日期选择器默认值
            let latestDate = '';
            try {
                const datesResp = await getAvailableDates();
                if (datesResp.success && datesResp.data && datesResp.data.length > 0) {
                    latestDate = datesResp.data[0]; // 降序排列，第一个即最新
                }
            } catch (e) { /* ignore */ }

            // 初始化日期选择器
            createDatePicker('#bindingStartDate', {
                allowInput: true,
                maxDate: 'today',
                defaultDate: latestDate || undefined,
                placeholder: '年-月-日'
            });
            createDatePicker('#bindingEndDate', {
                allowInput: true,
                maxDate: 'today',
                placeholder: '年-月-日'
            });

            document.getElementById('addBindingGroupBtn').addEventListener('click', () => {
                showBindingModal('新增比例组', null, latestDate);
            });

            document.getElementById('cancelBindingBtn').addEventListener('click', hideBindingModal);
            document.getElementById('addBindingUserBtn').addEventListener('click', () => {
                document.getElementById('bindingUserRows').appendChild(createBindingUserRow('', ''));
            });

            document.getElementById('bindingAccount').addEventListener('change', onBindingAccountChange);
            document.getElementById('bindingHolder').addEventListener('change', onBindingHolderChange);

            document.getElementById('bindingForm').addEventListener('submit', async function(e) {
                e.preventDefault();
                const errorEl = document.getElementById('bindingFormError');
                errorEl.classList.add('hidden');

                const account = document.getElementById('bindingAccount').value;
                const holder = document.getElementById('bindingHolder').value;
                const startDate = normalizeDateInput(document.getElementById('bindingStartDate').value);
                const endDate = normalizeDateInput(document.getElementById('bindingEndDate').value) || null;

                if (!account || !holder || !startDate) {
                    errorEl.textContent = '请填写账户、持有人和生效日期';
                    errorEl.classList.remove('hidden'); return;
                }

                const rows = [];
                let hasError = false;
                const seenUsers = new Set();
                document.querySelectorAll('#bindingUserRows > div').forEach(row => {
                    const username = row.querySelector('.binding-user').value;
                    const ratioVal = row.querySelector('.binding-ratio').value;
                    const ratio = parseFloat(ratioVal);
                    if (!username || isNaN(ratio)) { hasError = true; return; }
                    if (ratio <= 0 || ratio > 100) { hasError = true; return; }
                    if (seenUsers.has(username)) { hasError = true; return; }
                    seenUsers.add(username);
                    rows.push({ username, ratio });
                });

                if (hasError) {
                    errorEl.textContent = '请检查用户比例设置：用户名不能为空/重复，比例须在 0-100 之间';
                    errorEl.classList.remove('hidden'); return;
                }
                if (!rows.length) {
                    errorEl.textContent = '请至少添加一个用户的持有比例';
                    errorEl.classList.remove('hidden'); return;
                }

                const bindings = rows.map(r => ({ username: r.username, ratio: r.ratio / 100 }));

                const payload = { account, holder, start_date: startDate, end_date: endDate, bindings };

                try {
                    await batchSaveBindings(payload);
                    hideBindingModal(); loadBindings();
                } catch (err) {
                    errorEl.textContent = err.message || '保存失败';
                    errorEl.classList.remove('hidden');
                }
            });

        };

