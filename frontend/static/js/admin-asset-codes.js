        // ==================== 资产代码映射管理 ====================

        let pendingAssetCode = null; // code being added from trade form
        let duplicateAssetCodeData = null; // existing record data when duplicate found
        let currentAssetCodePage = 0;
        let assetCodePageSize = 20;
        let assetCodeTotal = 0;
        let assetCodeSortField = null;
        let assetCodeSortOrder = 'asc';
        let assetCodeOptionsCache = {};
        let assetCodeDeleteTarget = null;

        function fillAssetCodeForm(data) {
            const codeInput = document.getElementById('assetCodeFormCode');
            codeInput.value = data.代码 || '';
            document.getElementById('assetCodeFormName').value = data.名称 || '';
            document.getElementById('assetCodeFormCurrency').value = data.币种 || '';
            document.getElementById('assetCodeFormTsCode').value = data.TS代码 || '';
            document.getElementById('assetCodeFormTsCategory').value = data.TS类别 || '';
            document.getElementById('assetCodeFormAkCode').value = data.AK代码 || '';
            document.getElementById('assetCodeFormAkCategory').value = data.AK类别 || '';
            document.getElementById('assetCodeFormAssetMajor').value = data.资产大类 || '';
            document.getElementById('assetCodeFormAssetMinor').value = data.资产小类 || '';
            document.getElementById('assetCodeFormAssetDetail').value = data.资产细分 || '';
            document.getElementById('assetCodeFormAssetRegion').value = data.资产地区 || '';
            document.getElementById('assetCodeFormAssetForm').value = data.资产形态 || '';
            document.getElementById('assetCodeFormAssetAllocation').value = data.资产配置 || '';
            document.getElementById('assetCodeFormNavCategory').value = data.净值类别 || '';
            document.getElementById('assetCodeFormAssetMarket').value = data.资产市场 || '';
        }

        function showAssetCodeModal(mode, codeValue) {
            fillAssetCodeFormDatalists();
            const isEdit = mode === 'edit';
            document.getElementById('assetCodeModalTitle').textContent = isEdit ? '编辑资产代码映射' : '新增资产代码映射';
            document.getElementById('assetCodeFormError').classList.add('hidden');
            document.getElementById('assetCodeForm').reset();
            document.getElementById('assetCodeEditMode').value = '';

            const codeInput = document.getElementById('assetCodeFormCode');

            if (isEdit && duplicateAssetCodeData) {
                document.getElementById('assetCodeEditMode').value = 'edit';
                codeInput.value = duplicateAssetCodeData.代码 || codeValue || '';
                codeInput.readOnly = true;
                codeInput.classList.add('bg-gray-100', 'cursor-not-allowed');
                fillAssetCodeForm(duplicateAssetCodeData);
            } else {
                codeInput.value = codeValue || '';
                codeInput.readOnly = false;
                codeInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
                if (codeValue) {
                    // Trigger duplicate check after a short delay
                    setTimeout(() => checkAssetCodeDuplicate(), 300);
                }
            }

            document.getElementById('assetCodeModal').classList.remove('hidden');
        }

        function hideAssetCodeModal() {
            document.getElementById('assetCodeModal').classList.add('hidden');
            pendingAssetCode = null;
            duplicateAssetCodeData = null;
        }

        async function checkAssetCodeDuplicate() {
            const code = document.getElementById('assetCodeFormCode').value.trim();
            const editMode = document.getElementById('assetCodeEditMode').value;
            if (!code || editMode === 'edit') return;

            try {
                const result = await getAssetCodeFull(code);
                if (result.success && result.data) {
                    duplicateAssetCodeData = result.data;
                    showAssetCodeDuplicateModal(result.data);
                }
            } catch (e) {
                // 404 means code doesn't exist — that's fine for new entries
                duplicateAssetCodeData = null;
            }
        }

        function showAssetCodeDuplicateModal(existingData) {
            const msgEl = document.getElementById('assetCodeDuplicateMessage');
            const fields = [
                ['代码', existingData.代码],
                ['名称', existingData.名称],
                ['币种', existingData.币种],
                ['TS代码', existingData.TS代码],
                ['TS类别', existingData.TS类别],
                ['AK代码', existingData.AK代码],
                ['AK类别', existingData.AK类别],
                ['资产大类', existingData.资产大类],
                ['资产小类', existingData.资产小类],
                ['资产细分', existingData.资产细分],
                ['资产地区', existingData.资产地区],
                ['资产形态', existingData.资产形态],
                ['资产配置', existingData.资产配置],
                ['净值类别', existingData.净值类别],
                ['资产市场', existingData.资产市场]
            ].filter(function(f) { return f[1]; });

            msgEl.innerHTML = '代码 <strong>' + existingData.代码 + '</strong> 已存在：<br>' +
                fields.map(function(f) { return f[0] + ': ' + f[1]; }).join('<br>');

            document.getElementById('assetCodeDuplicateModal').classList.remove('hidden');
        }

        function hideAssetCodeDuplicateModal() {
            document.getElementById('assetCodeDuplicateModal').classList.add('hidden');
        }

        async function saveAssetCode() {
            const errorEl = document.getElementById('assetCodeFormError');
            errorEl.classList.add('hidden');

            const editMode = document.getElementById('assetCodeEditMode').value;
            const code = document.getElementById('assetCodeFormCode').value.trim();
            const name = document.getElementById('assetCodeFormName').value.trim();

            if (!code || !name) {
                errorEl.textContent = '代码和名称为必填项';
                errorEl.classList.remove('hidden');
                return;
            }

            const payload = {
                code: code,
                name: name,
                currency: document.getElementById('assetCodeFormCurrency').value.trim() || null,
                ts_code: document.getElementById('assetCodeFormTsCode').value.trim() || null,
                ts_category: document.getElementById('assetCodeFormTsCategory').value.trim() || null,
                ak_code: document.getElementById('assetCodeFormAkCode').value.trim() || null,
                ak_category: document.getElementById('assetCodeFormAkCategory').value.trim() || null,
                asset_major: document.getElementById('assetCodeFormAssetMajor').value.trim() || null,
                asset_minor: document.getElementById('assetCodeFormAssetMinor').value.trim() || null,
                asset_detail: document.getElementById('assetCodeFormAssetDetail').value.trim() || null,
                asset_region: document.getElementById('assetCodeFormAssetRegion').value.trim() || null,
                asset_form: document.getElementById('assetCodeFormAssetForm').value.trim() || null,
                asset_allocation: document.getElementById('assetCodeFormAssetAllocation').value.trim() || null,
                nav_category: document.getElementById('assetCodeFormNavCategory').value.trim() || null,
                asset_market: document.getElementById('assetCodeFormAssetMarket').value.trim() || null
            };

            try {
                if (editMode === 'edit') {
                    await updateAssetCode(code, payload);
                } else {
                    await createAssetCode(payload);
                }

                await refreshAssetCodesCache();
                await loadAssetCodeOptions();

                // 从交易表单触发的：回填代码、名称、币种
                if (!editMode && code) {
                    const tradeCodeInput = document.getElementById('tradeCode');
                    const tradeNameInput = document.getElementById('tradeName');
                    if (tradeCodeInput && tradeNameInput) {
                        tradeCodeInput.value = code;
                        tradeNameInput.value = name;
                        const currencyInput = document.getElementById('tradeCurrency');
                        if (currencyInput) {
                            currencyInput.value = payload.currency || '';
                        }
                        setCodeNameLock(tradeCodeInput, tradeNameInput, 'name');
                    }
                }

                hideAssetCodeModal();
                loadAssetCodeList();
            } catch (e) {
                errorEl.textContent = e.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        }

        async function refreshAssetCodesCache() {
            try {
                const result = await getTradeOptions();
                if (result.success && result.data) {
                    assetCodesCache = result.data.asset_codes || [];
                    fillDatalist('tradeCodeList', (result.data.codes || []));
                    fillDatalist('tradeNameList', (result.data.names || []));
                }
            } catch (e) {
                console.error('刷新资产代码缓存失败:', e);
            }
        }

        // ==================== 资产代码映射列表管理 ====================

        async function loadAssetCodeOptions() {
            try {
                const res = await getAssetCodeOptions();
                if (res.success && res.data) {
                    assetCodeOptionsCache = res.data;
                    fillAssetCodeFilterSelect('acFilterAssetMajor', assetCodeOptionsCache['资产大类'] || []);
                    fillAssetCodeFilterSelect('acFilterAssetMinor', assetCodeOptionsCache['资产小类'] || []);
                    fillAssetCodeFilterSelect('acFilterNavCategory', assetCodeOptionsCache['净值类别'] || []);
                    fillAssetCodeFilterSelect('acFilterAssetMarket', assetCodeOptionsCache['资产市场'] || []);
                    fillAssetCodeFilterSelect('acFilterCurrency', assetCodeOptionsCache['币种'] || []);
                    fillAssetCodeFormDatalists();
                }
            } catch (e) {
                console.error('加载资产代码筛选选项失败:', e);
            }
        }

        function fillAssetCodeFormDatalists() {
            const fieldMap = {
                'TS代码': 'acFormTsCodeList',
                'TS类别': 'acFormTsCategoryList',
                'AK代码': 'acFormAkCodeList',
                'AK类别': 'acFormAkCategoryList',
                '资产大类': 'acFormAssetMajorList',
                '资产小类': 'acFormAssetMinorList',
                '资产细分': 'acFormAssetDetailList',
                '资产地区': 'acFormAssetRegionList',
                '资产形态': 'acFormAssetFormList',
                '资产配置': 'acFormAssetAllocationList',
                '净值类别': 'acFormNavCategoryList',
                '资产市场': 'acFormAssetMarketList',
                '币种': 'acFormCurrencyList'
            };
            for (const [field, datalistId] of Object.entries(fieldMap)) {
                const datalist = document.getElementById(datalistId);
                if (!datalist) continue;
                datalist.innerHTML = '';
                const values = assetCodeOptionsCache[field] || [];
                values.forEach(function(v) {
                    const opt = document.createElement('option');
                    opt.value = v;
                    datalist.appendChild(opt);
                });
            }
        }

        function fillAssetCodeFilterSelect(selectId, values) {
            const select = document.getElementById(selectId);
            if (!select) return;
            const currentValue = select.value;
            select.innerHTML = '<option value="">全部</option>';
            (Array.isArray(values) ? values : []).forEach(value => {
                const option = document.createElement('option');
                option.value = value;
                option.textContent = value;
                select.appendChild(option);
            });
            select.value = currentValue;
        }

        async function loadAssetCodeList() {
            document.getElementById('assetCodeLoadingOverlay').classList.remove('hidden');

            const filters = {
                keyword: document.getElementById('acFilterKeyword').value.trim() || undefined,
                asset_major: document.getElementById('acFilterAssetMajor').value || undefined,
                asset_minor: document.getElementById('acFilterAssetMinor').value || undefined,
                nav_category: document.getElementById('acFilterNavCategory').value || undefined,
                asset_market: document.getElementById('acFilterAssetMarket').value || undefined,
                currency: document.getElementById('acFilterCurrency').value || undefined,
                page: currentAssetCodePage,
                page_size: assetCodePageSize,
                sort_field: assetCodeSortField || undefined,
                sort_order: assetCodeSortOrder || undefined
            };

            try {
                const res = await listAssetCodesPaginated(filters);
                if (res.success) {
                    assetCodeTotal = res.total || 0;
                    renderAssetCodeTable(res.data || []);
                } else {
                    throw new Error(res.message || '查询失败');
                }
            } catch (e) {
                document.getElementById('assetCodeTableBody').innerHTML = '';
                document.getElementById('assetCodeEmptyState').classList.remove('hidden');
                updatePagination('assetCodePagination', currentAssetCodePage, assetCodePageSize, 0);
                console.error('加载资产代码列表失败:', e);
            } finally {
                document.getElementById('assetCodeLoadingOverlay').classList.add('hidden');
            }
        }

        function renderAssetCodeTable(rows) {
            const tbody = document.getElementById('assetCodeTableBody');
            tbody.innerHTML = '';
            if (!rows.length) {
                document.getElementById('assetCodeEmptyState').classList.remove('hidden');
                updatePagination('assetCodePagination', currentAssetCodePage, assetCodePageSize, 0);
                return;
            }
            document.getElementById('assetCodeEmptyState').classList.add('hidden');

            document.querySelectorAll('#assetCodeTableContainer .sort-indicator').forEach(el => {
                el.classList.remove('desc', 'asc');
            });
            if (assetCodeSortField) {
                const activeTh = document.querySelector('#assetCodeTableContainer th[data-ac-sort="' + assetCodeSortField.replace(/"/g, '\\"') + '"] .sort-indicator');
                if (activeTh) activeTh.classList.add(assetCodeSortOrder);
            }

            rows.forEach(r => {
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-gray-50 transition-colors';
                tr.innerHTML =
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap font-mono font-medium">' + escapeHtml(r.代码 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">' + escapeHtml(r.名称 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.币种 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.TS代码 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.TS类别 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.AK代码 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.AK类别 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">' + escapeHtml(r.资产大类 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">' + escapeHtml(r.资产小类 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.资产细分 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.资产地区 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.资产形态 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.资产配置 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">' + escapeHtml(r.净值类别 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">' + escapeHtml(r.资产市场 || '') + '</td>' +
                    '<td class="px-2 py-2 text-[13px] text-center whitespace-nowrap">' +
                        '<button class="ac-copy-btn text-secondary hover:underline mr-1" data-code="' + escapeHtml(r.代码 || '') + '">复制</button>' +
                        '<button class="ac-edit-btn text-primary hover:underline mr-1" data-code="' + escapeHtml(r.代码 || '') + '">编辑</button>' +
                        '<button class="ac-delete-btn text-danger hover:underline" data-code="' + escapeHtml(r.代码 || '') + '">删除</button>' +
                    '</td>';
                tbody.appendChild(tr);
            });

            tbody.querySelectorAll('.ac-copy-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    try {
                        const res = await getAssetCodeFull(btn.dataset.code);
                        if (res.success && res.data) {
                            openAssetCodeCopyFromList(res.data);
                        } else {
                            alert('获取记录详情失败');
                        }
                    } catch (e) { alert('获取记录详情失败: ' + e.message); }
                });
            });
            tbody.querySelectorAll('.ac-edit-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    try {
                        const res = await getAssetCodeFull(btn.dataset.code);
                        if (res.success && res.data) {
                            openAssetCodeEditFromList(res.data);
                        } else {
                            alert('获取记录详情失败');
                        }
                    } catch (e) { alert('获取记录详情失败: ' + e.message); }
                });
            });
            tbody.querySelectorAll('.ac-delete-btn').forEach(btn => {
                btn.addEventListener('click', () => showAssetCodeDeleteConfirm(btn.dataset.code));
            });

            updatePagination('assetCodePagination', currentAssetCodePage, assetCodePageSize, assetCodeTotal);
        }

        function openAssetCodeEditFromList(data) {
            duplicateAssetCodeData = data;
            document.getElementById('assetCodeEditMode').value = 'edit';
            document.getElementById('assetCodeModalTitle').textContent = '编辑资产代码映射';
            document.getElementById('assetCodeFormError').classList.add('hidden');
            document.getElementById('assetCodeForm').reset();

            const codeInput = document.getElementById('assetCodeFormCode');
            codeInput.readOnly = true;
            codeInput.classList.add('bg-gray-100', 'cursor-not-allowed');
            fillAssetCodeForm(data);

            document.getElementById('assetCodeModal').classList.remove('hidden');
        }

        function openAssetCodeCopyFromList(data) {
            duplicateAssetCodeData = null;
            document.getElementById('assetCodeEditMode').value = '';
            document.getElementById('assetCodeModalTitle').textContent = '复制资产代码映射';
            document.getElementById('assetCodeFormError').classList.add('hidden');
            document.getElementById('assetCodeForm').reset();

            const codeInput = document.getElementById('assetCodeFormCode');
            codeInput.readOnly = false;
            codeInput.classList.remove('bg-gray-100', 'cursor-not-allowed');
            fillAssetCodeForm(data);

            document.getElementById('assetCodeModal').classList.remove('hidden');
        }

        function showAssetCodeDeleteConfirm(code) {
            assetCodeDeleteTarget = code;
            showDeleteConfirm('确定要删除资产代码映射 "' + code + '" 吗？删除前会检查交易表和快照表中的引用，有引用则无法删除。', async function() {
                if (!assetCodeDeleteTarget) return;
                try {
                    const res = await deleteAssetCode(assetCodeDeleteTarget);
                    const target = assetCodeDeleteTarget;
                    assetCodeDeleteTarget = null;
                    if (res.success) {
                        await refreshAssetCodesCache();
                        await loadAssetCodeOptions();
                        loadAssetCodeList();
                        if (typeof loadTradeOptions === 'function') loadTradeOptions();
                    } else {
                        alert(res.message || '删除失败');
                    }
                } catch (e) { alert('删除失败: ' + e.message); }
            });
        }

        async function saveAssetCodeFromList() {
            const errorEl = document.getElementById('assetCodeFormError');
            errorEl.classList.add('hidden');

            const editMode = document.getElementById('assetCodeEditMode').value;
            const code = document.getElementById('assetCodeFormCode').value.trim();
            const name = document.getElementById('assetCodeFormName').value.trim();

            if (!code || !name) {
                errorEl.textContent = '代码和名称为必填项';
                errorEl.classList.remove('hidden');
                return;
            }

            const payload = {
                code: code,
                name: name,
                currency: document.getElementById('assetCodeFormCurrency').value.trim() || null,
                ts_code: document.getElementById('assetCodeFormTsCode').value.trim() || null,
                ts_category: document.getElementById('assetCodeFormTsCategory').value.trim() || null,
                ak_code: document.getElementById('assetCodeFormAkCode').value.trim() || null,
                ak_category: document.getElementById('assetCodeFormAkCategory').value.trim() || null,
                asset_major: document.getElementById('assetCodeFormAssetMajor').value.trim() || null,
                asset_minor: document.getElementById('assetCodeFormAssetMinor').value.trim() || null,
                asset_detail: document.getElementById('assetCodeFormAssetDetail').value.trim() || null,
                asset_region: document.getElementById('assetCodeFormAssetRegion').value.trim() || null,
                asset_form: document.getElementById('assetCodeFormAssetForm').value.trim() || null,
                asset_allocation: document.getElementById('assetCodeFormAssetAllocation').value.trim() || null,
                nav_category: document.getElementById('assetCodeFormNavCategory').value.trim() || null,
                asset_market: document.getElementById('assetCodeFormAssetMarket').value.trim() || null
            };

            try {
                if (editMode === 'edit') {
                    await updateAssetCode(code, payload);
                } else {
                    await createAssetCode(payload);
                }

                await refreshAssetCodesCache();
                await loadAssetCodeOptions();
                hideAssetCodeModal();
                loadAssetCodeList();
            } catch (e) {
                errorEl.textContent = e.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        }

        // ==================== 页面入口（独立页面模式） ====================
        async function initAssetCodesPage() {
            await loadAssetCodeOptions();
            fillAssetCodeFormDatalists();
            loadAssetCodeList();

            document.getElementById('assetCodeFormCode').addEventListener('change', checkAssetCodeDuplicate);
            document.getElementById('cancelAssetCodeBtn').addEventListener('click', hideAssetCodeModal);
            document.getElementById('assetCodeForm').addEventListener('submit', async function(e) {
                e.preventDefault();
                await saveAssetCode();
            });
            document.getElementById('addAssetCodeBtn').addEventListener('click', function() {
                showAssetCodeModal('create', '');
            });
            document.getElementById('searchAssetCodeBtn').addEventListener('click', function() {
                currentAssetCodePage = 0;
                assetCodeSortField = null;
                assetCodeSortOrder = 'asc';
                loadAssetCodeList();
            });
            document.getElementById('resetAssetCodeFilterBtn').addEventListener('click', function() {
                document.getElementById('acFilterKeyword').value = '';
                document.getElementById('acFilterAssetMajor').value = '';
                document.getElementById('acFilterAssetMinor').value = '';
                document.getElementById('acFilterNavCategory').value = '';
                document.getElementById('acFilterAssetMarket').value = '';
                document.getElementById('acFilterCurrency').value = '';
                currentAssetCodePage = 0;
                assetCodeSortField = null;
                assetCodeSortOrder = 'asc';
                loadAssetCodeList();
            });
            renderPagination('assetCodePagination');
            bindPaginationEvents('assetCodePagination', {
                onFirst: () => { if (currentAssetCodePage > 0) { currentAssetCodePage = 0; loadAssetCodeList(); } },
                onPrev: () => { if (currentAssetCodePage > 0) { currentAssetCodePage--; loadAssetCodeList(); } },
                onNext: () => { if ((currentAssetCodePage + 1) * assetCodePageSize < assetCodeTotal) { currentAssetCodePage++; loadAssetCodeList(); } },
                onLast: () => { const lp = Math.ceil(assetCodeTotal / assetCodePageSize) - 1; if (currentAssetCodePage < lp) { currentAssetCodePage = lp; loadAssetCodeList(); } },
                onPageSizeChange: (newSize) => { assetCodePageSize = newSize; currentAssetCodePage = 0; loadAssetCodeList(); }
            });
            document.getElementById('assetCodeTableContainer').addEventListener('click', function(e) {
                const th = e.target.closest('.sortable-header');
                if (!th) return;
                const field = th.dataset.acSort;
                if (assetCodeSortField === field) {
                    assetCodeSortOrder = assetCodeSortOrder === 'desc' ? 'asc' : 'desc';
                } else {
                    assetCodeSortField = field;
                    assetCodeSortOrder = 'desc';
                }
                currentAssetCodePage = 0;
                loadAssetCodeList();
            });

            // 重复代码弹窗按钮
            document.getElementById('cancelAssetCodeDuplicateBtn').addEventListener('click', function() {
                hideAssetCodeDuplicateModal();
                duplicateAssetCodeData = null;
                document.getElementById('assetCodeFormCode').value = '';
                document.getElementById('assetCodeFormCode').focus();
            });
            document.getElementById('editAssetCodeDuplicateBtn').addEventListener('click', function() {
                hideAssetCodeDuplicateModal();
                if (duplicateAssetCodeData) {
                    showAssetCodeModal('edit', duplicateAssetCodeData.代码);
                }
            });
        }

        window._tabInit = window._tabInit || {};
        window._tabInit['asset-codes'] = async function initAssetCodesTab() {
            await initAssetCodesPage();
            return;
            await loadAssetCodeOptions();
            fillAssetCodeFormDatalists();
            loadAssetCodeList();

            // Asset code modal event listeners
            document.getElementById('assetCodeFormCode').addEventListener('change', checkAssetCodeDuplicate);
            document.getElementById('cancelAssetCodeBtn').addEventListener('click', hideAssetCodeModal);
            document.getElementById('assetCodeForm').addEventListener('submit', async function(e) {
                e.preventDefault();
                await saveAssetCode();
            });
            document.getElementById('cancelAssetCodeDuplicateBtn').addEventListener('click', function() {
                hideAssetCodeDuplicateModal();
                duplicateAssetCodeData = null;
                document.getElementById('assetCodeFormCode').value = '';
                document.getElementById('assetCodeFormCode').focus();
            });
            document.getElementById('editAssetCodeDuplicateBtn').addEventListener('click', function() {
                hideAssetCodeDuplicateModal();
                if (duplicateAssetCodeData) {
                    showAssetCodeModal('edit', duplicateAssetCodeData.代码);
                }
            });

            // ==================== 资产代码映射列表事件绑定 ====================
            document.getElementById('addAssetCodeBtn').addEventListener('click', () => {
                document.getElementById('assetCodeEditMode').value = '';
                showAssetCodeModal('create', '');
            });
            document.getElementById('searchAssetCodeBtn').addEventListener('click', () => {
                currentAssetCodePage = 0;
                assetCodeSortField = null;
                assetCodeSortOrder = 'asc';
                loadAssetCodeList();
            });
            document.getElementById('resetAssetCodeFilterBtn').addEventListener('click', () => {
                document.getElementById('acFilterKeyword').value = '';
                document.getElementById('acFilterAssetMajor').value = '';
                document.getElementById('acFilterAssetMinor').value = '';
                document.getElementById('acFilterNavCategory').value = '';
                document.getElementById('acFilterAssetMarket').value = '';
                document.getElementById('acFilterCurrency').value = '';
                currentAssetCodePage = 0;
                assetCodeSortField = null;
                assetCodeSortOrder = 'asc';
                loadAssetCodeList();
            });
            renderPagination('assetCodePagination');
            bindPaginationEvents('assetCodePagination', {
                onFirst: () => { if (currentAssetCodePage > 0) { currentAssetCodePage = 0; loadAssetCodeList(); } },
                onPrev: () => { if (currentAssetCodePage > 0) { currentAssetCodePage--; loadAssetCodeList(); } },
                onNext: () => { if ((currentAssetCodePage + 1) * assetCodePageSize < assetCodeTotal) { currentAssetCodePage++; loadAssetCodeList(); } },
                onLast: () => { const lp = Math.ceil(assetCodeTotal / assetCodePageSize) - 1; if (currentAssetCodePage < lp) { currentAssetCodePage = lp; loadAssetCodeList(); } },
                onPageSizeChange: (newSize) => { assetCodePageSize = newSize; currentAssetCodePage = 0; loadAssetCodeList(); }
            });
            document.getElementById('assetCodeTableContainer').addEventListener('click', function(e) {
                const th = e.target.closest('.sortable-header');
                if (!th) return;
                const field = th.dataset.acSort;
                if (assetCodeSortField === field) {
                    assetCodeSortOrder = assetCodeSortOrder === 'desc' ? 'asc' : 'desc';
                } else {
                    assetCodeSortField = field;
                    assetCodeSortOrder = 'desc';
                }
                currentAssetCodePage = 0;
                loadAssetCodeList();
            });
        };

