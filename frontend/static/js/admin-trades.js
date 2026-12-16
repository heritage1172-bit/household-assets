        // ==================== 交易记录管理 ====================

        let currentTradePage = 0;
        let tradePageSize = 20;
        let tradeTotal = 0;
        let useDefaultTrades = true;
        let tradeSortField = null;
        let tradeSortOrder = 'desc';
        let tradeDataCache = [];
        let pendingTradePayload = null;
        let tradeDeleteTarget = null;

        const SUBTYPE_MAP = {
            '配置': ['配置'],
            '交易': ['普通交易', '新股中签', '新债中签', '短期套利', '股票配债']
        };

        function updateSubtypeOptions() {
            const typeSelect = document.getElementById('tradePortfolioType');
            const subtypeSelect = document.getElementById('tradePortfolioSubtype');
            const selectedType = typeSelect.value;
            subtypeSelect.innerHTML = '';
            if (!selectedType) {
                subtypeSelect.innerHTML = '<option value="">请先选择投资类型</option>';
                return;
            }
            const options = SUBTYPE_MAP[selectedType] || [];
            options.forEach(opt => {
                const option = document.createElement('option');
                option.value = opt;
                option.textContent = opt;
                subtypeSelect.appendChild(option);
            });
        }

        function computeTradeAmount() {
            const operation = document.getElementById('tradeOperation').value;
            if (operation === '现金分红') return;
            const qty = parseFloat(document.getElementById('tradeQuantity').value) || 0;
            const price = parseFloat(document.getElementById('tradePrice').value) || 0;
            const amountInput = document.getElementById('tradeAmount');
            if (qty > 0 && price > 0) {
                amountInput.value = parseFloat((qty * price).toFixed(2));
            }
        }

        function selectZeroFeeValue() {
            if (parseFloat(this.value) === 0) this.select();
        }

        /**
         * 安全求值四则运算表达式（支持 + - * / 和括号）
         * 由于生产环境 CSP 禁止 eval/Function（无 unsafe-eval），此处使用递归下降解析器
         * @param {string} expr 已归一化的表达式（仅含数字、+、-、*、/、.、(、)）
         * @returns {number|null} 计算结果；表达式非法或除零时返回 null
         */
        function evaluateArithmetic(expr) {
            var pos = 0;

            function skipSpace() {
                while (expr[pos] === ' ') pos++;
            }

            function parseNumber() {
                skipSpace();
                var start = pos;
                while (pos < expr.length && /[\d.]/.test(expr[pos])) pos++;
                var token = expr.slice(start, pos);
                // 校验数字格式，排除 "1.2.3"、"1.." 等非法写法
                if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(token)) return null;
                var num = parseFloat(token);
                return isNaN(num) ? null : num;
            }

            function parseFactor() {
                skipSpace();
                var ch = expr[pos];
                if (ch === '+') {
                    pos++;
                    return parseFactor();
                }
                if (ch === '-') {
                    pos++;
                    var negated = parseFactor();
                    return negated === null ? null : -negated;
                }
                if (ch === '(') {
                    pos++;
                    var inner = parseExpression();
                    if (inner === null) return null;
                    skipSpace();
                    if (expr[pos] !== ')') return null;
                    pos++;
                    return inner;
                }
                return parseNumber();
            }

            function parseTerm() {
                var value = parseFactor();
                if (value === null) return null;
                while (true) {
                    skipSpace();
                    var op = expr[pos];
                    if (op !== '*' && op !== '/') break;
                    pos++;
                    var rhs = parseFactor();
                    if (rhs === null) return null;
                    if (op === '*') {
                        value *= rhs;
                    } else {
                        if (rhs === 0) return null;
                        value /= rhs;
                    }
                }
                return value;
            }

            function parseExpression() {
                var value = parseTerm();
                if (value === null) return null;
                while (true) {
                    skipSpace();
                    var op = expr[pos];
                    if (op !== '+' && op !== '-') break;
                    pos++;
                    var rhs = parseTerm();
                    if (rhs === null) return null;
                    value = op === '+' ? value + rhs : value - rhs;
                }
                return value;
            }

            var result = parseExpression();
            skipSpace();
            // 必须完整消费整个表达式，避免 "1+2abc" 之类的部分解析
            return (result === null || pos !== expr.length) ? null : result;
        }

        /**
         * 手续费自动计算：支持直接输入算式（如 1+2.3、100+50-20、5.5*3、200/4）
         * 兼容 = 开头写法；输入完成后按 Enter 或失焦时自动计算并替换为结果值
         */
        function evaluateFeeExpression() {
            var raw = this.value.trim();
            if (!raw) {
                this.value = 0;
                return;
            }
            // 全角符号、千分位逗号归一化，方便中文输入法下直接输入算式
            var expr = raw
                .replace(/[（]/g, '(').replace(/[）]/g, ')')
                .replace(/[＋]/g, '+').replace(/[－—]/g, '-')
                .replace(/[×＊]/g, '*').replace(/[÷／]/g, '/')
                .replace(/[,，]/g, '')
                .replace(/\s+/g, '');
            if (expr.startsWith('=')) expr = expr.substring(1);
            if (!expr) {
                this.value = 0;
                return;
            }
            // 纯数字无需计算，仅做数值归一化（手续费不允许为负）
            if (/^-?\d+(\.\d+)?$/.test(expr)) {
                this.value = parseFloat(Math.max(0, parseFloat(expr)).toFixed(4));
                return;
            }
            var result = evaluateArithmetic(expr);
            if (result !== null && isFinite(result)) {
                // 手续费不允许为负，保留 4 位小数消除浮点误差
                this.value = parseFloat(Math.max(0, result).toFixed(4));
            }
        }

        function onTradeOperationChange() {
            const operation = document.getElementById('tradeOperation').value;
            const isCashDividend = operation === '现金分红';
            const fields = ['tradeQuantity', 'tradePrice'];
            const amountInput = document.getElementById('tradeAmount');
            const amountHint = document.getElementById('tradeAmountHint');

            fields.forEach(function(id) {
                const el = document.getElementById(id);
                if (isCashDividend) {
                    el.value = '';
                    el.disabled = true;
                    el.classList.add('bg-gray-100', 'cursor-not-allowed');
                    el.required = false;
                } else {
                    el.disabled = false;
                    el.classList.remove('bg-gray-100', 'cursor-not-allowed');
                }
            });

            if (isCashDividend) {
                amountInput.value = '';
                amountInput.readOnly = false;
                amountInput.classList.remove('bg-gray-50', 'text-gray-500', 'cursor-not-allowed');
                amountInput.classList.add('border-gray-300');
                amountInput.required = true;
                amountHint.textContent = '请输入现金分红金额';
            } else {
                amountInput.readOnly = true;
                amountInput.classList.add('bg-gray-50', 'text-gray-500', 'cursor-not-allowed');
                amountInput.classList.remove('border-gray-300');
                amountInput.required = false;
                amountHint.textContent = '自动计算：数量 x 价格';
            }
        }

        function showTradeModal(mode, tradeData) {
            const isEdit = mode === 'edit';
            const isCopy = mode === 'copy';
            document.getElementById('tradeModalTitle').textContent = isEdit ? '编辑交易记录' : (isCopy ? '复制交易记录' : '新增交易记录');
            document.getElementById('tradeFormError').classList.add('hidden');
            document.getElementById('tradeForm').reset();
            if (window.tradeDatePicker) {
                window.tradeDatePicker.clear();
            }
            setCodeNameLock(document.getElementById('tradeCode'), document.getElementById('tradeName'));

            if ((isEdit || isCopy) && tradeData) {
                document.getElementById('editTradeId').value = isEdit ? tradeData.id : '';
                document.getElementById('tradeOperation').value = tradeData.操作 || '';
                onTradeOperationChange();
                document.getElementById('tradeAccount').value = tradeData.账户 || '';
                document.getElementById('tradeHolder').value = tradeData.持有人 || '';
                document.getElementById('tradeCode').value = tradeData.代码 || '';
                document.getElementById('tradeName').value = tradeData.名称 || '';
                document.getElementById('tradeDate').value = formatDateForInput(tradeData.日期);
                if (window.tradeDatePicker) {
                    window.tradeDatePicker.setDate(formatDateForInput(tradeData.日期), false);
                }
                document.getElementById('tradeQuantity').value = tradeData.数量 || '';
                document.getElementById('tradePrice').value = tradeData.价格 || '';
                document.getElementById('tradeAmount').value = tradeData.金额 || '';
                document.getElementById('tradeFee').value = tradeData.手续费 || 0;
                document.getElementById('tradePortfolioType').value = tradeData.投资类型 || '';
                updateSubtypeOptions();
                document.getElementById('tradePortfolioSubtype').value = tradeData.投资子类型 || '';
                document.getElementById('tradeCurrency').value = tradeData.币种 || '';
                if (document.getElementById('tradeCode').value.trim() && document.getElementById('tradeName').value.trim()) {
                    setCodeNameLock(document.getElementById('tradeCode'), document.getElementById('tradeName'), 'name');
                }
                document.getElementById('tradeRemark').value = tradeData.备注 || '';
            } else {
                document.getElementById('editTradeId').value = '';
                updateSubtypeOptions();
                onTradeOperationChange();
            }
            document.getElementById('tradeModal').classList.remove('hidden');
        }

        function hideTradeModal() { document.getElementById('tradeModal').classList.add('hidden'); }

        function showTradeDuplicateModal(duplicates) {
            const listEl = document.getElementById('tradeDuplicateList');
            listEl.innerHTML = duplicates.map(function(d) {
                return '<div class="px-3 py-2 border-b border-gray-100 text-sm">' +
                    '<span class="font-medium">ID: ' + d.id + '</span> | ' +
                    (d.名称 || '') + ' | ' +
                    (d.日期 || '') + ' | ' +
                    (d.操作 || '') + ' | ' +
                    '数量:' + (d.数量 || '') + ' | ' +
                    '价格:' + (d.价格 || '') + ' | ' +
                    '金额:' + (d.金额 || '') +
                    '</div>';
            }).join('');
            document.getElementById('tradeDuplicateModal').classList.remove('hidden');
        }

        function hideTradeDuplicateModal() {
            document.getElementById('tradeDuplicateModal').classList.add('hidden');
            pendingTradePayload = null;
        }

        function normalizeDateInput(raw) {
            if (!raw || !raw.trim()) return '';
            var s = raw.trim();
            // 20260101
            if (/^\d{8}$/.test(s)) {
                return s.slice(0, 4) + '-' + s.slice(4, 6) + '-' + s.slice(6, 8);
            }
            // 2026-1-1 or 2026/1/1
            var parts = s.split(/[-/]/);
            if (parts.length === 3) {
                var y = parts[0], m = parts[1], d = parts[2];
                if (y.length === 4 && m.length >= 1 && m.length <= 2 && d.length >= 1 && d.length <= 2) {
                    return y + '-' + m.padStart(2, '0') + '-' + d.padStart(2, '0');
                }
            }
            // already YYYY-MM-DD or unparseable — return as-is
            return s;
        }

        function formatDateForInput(dateVal) {
            if (!dateVal) return '';
            if (typeof dateVal === 'string') {
                // Handle YYYY-MM-DD or YYYYMMDD or datetime strings
                const d = dateVal.replace(/-/g, '');
                if (d.length === 8) {
                    return `${d.slice(0,4)}-${d.slice(4,6)}-${d.slice(6,8)}`;
                }
                return dateVal.split('T')[0];
            }
            if (dateVal instanceof Date) {
                return dateVal.toISOString().split('T')[0];
            }
            return '';
        }

        async function loadTrades() {
            document.getElementById('tradeLoadingOverlay').classList.remove('hidden');

            const filters = {
                account: document.getElementById('filterAccount').value.trim() || undefined,
                holder: document.getElementById('filterHolder').value.trim() || undefined,
                keyword: document.getElementById('filterKeyword').value.trim() || undefined,
                operation: document.getElementById('filterOperation').value || undefined,
                start_date: normalizeDateInput(document.getElementById('filterStartDate').value) || undefined,
                end_date: normalizeDateInput(document.getElementById('filterEndDate').value) || undefined,
                limit: tradePageSize,
                offset: currentTradePage * tradePageSize,
                sort_field: tradeSortField || undefined,
                sort_order: tradeSortOrder || undefined
            };

            try {
                let res;
                if (useDefaultTrades) {
                    res = await getDefaultTrades({ limit: tradePageSize, offset: currentTradePage * tradePageSize });
                } else {
                    res = await listTrades(filters);
                }
                if (res.success) {
                    tradeTotal = res.total || 0;
                    tradeDataCache = res.data || [];
                    renderTrades(tradeDataCache);
                } else {
                    throw new Error(res.message || '查询失败');
                }
            } catch (e) {
                document.getElementById('tradeTableBody').innerHTML = '';
                document.getElementById('tradeEmptyState').classList.remove('hidden');
                updatePagination('tradePagination', currentTradePage, tradePageSize, 0);
                console.error('加载交易记录失败:', e);
            } finally {
                document.getElementById('tradeLoadingOverlay').classList.add('hidden');
            }
        }

        function renderTrades(trades) {
            const tbody = document.getElementById('tradeTableBody');
            tbody.innerHTML = '';
            if (!trades.length) {
                document.getElementById('tradeEmptyState').classList.remove('hidden');
                updatePagination('tradePagination', currentTradePage, tradePageSize, 0);
                return;
            }
            document.getElementById('tradeEmptyState').classList.add('hidden');

            // 更新表头排序指示器（排序由后端完成）
            document.querySelectorAll('#tradeTableContainer .sort-indicator').forEach(el => {
                el.classList.remove('desc', 'asc');
            });
            if (tradeSortField) {
                const activeTh = document.querySelector('#tradeTableContainer th[data-sort="' + tradeSortField.replace(/"/g, '\\"') + '"] .sort-indicator');
                if (activeTh) activeTh.classList.add(tradeSortOrder);
            }

            const opColors = {
                '买入': 'text-success',
                '卖出': 'text-danger',
                '红利再投': 'text-primary',
                '现金分红': 'text-warning'
            };

            trades.forEach(t => {
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-gray-50 transition-colors';
                const opClass = opColors[t.操作] || 'text-gray-600';
                tr.innerHTML = `
                    <td class="hidden" data-trade-col="id">${t.id || ''}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">${formatDateForInput(t.日期)}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">${escapeHtml(t.账户 || '')}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap">${escapeHtml(t.持有人 || '')}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 whitespace-nowrap font-mono">${escapeHtml(t.代码 || '')}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 truncate" title="${escapeHtml(t.名称 || '')}">${escapeHtml(t.名称 || '')}</td>
                    <td class="px-2 py-2 text-[13px] ${opClass} font-medium whitespace-nowrap">${t.操作 || ''}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap">${formatNum(t.数量)}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 text-right whitespace-nowrap">${formatNum(t.价格)}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-700 text-right font-medium whitespace-nowrap">${formatNum(t.金额)}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-500 text-right whitespace-nowrap">${formatNum(t.手续费)}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">${t.投资类型 || ''}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-600 whitespace-nowrap">${t.投资子类型 || ''}</td>
                    <td class="px-2 py-2 text-[13px] text-gray-500 whitespace-nowrap">${t.币种 || ''}</td>
                    <td class="px-2 py-2 text-[13px] text-center whitespace-nowrap">
                        <button class="trade-copy-btn text-secondary hover:underline mr-1" data-id="${t.id}">复制</button>
                        <button class="trade-edit-btn text-primary hover:underline mr-1" data-id="${t.id}">编辑</button>
                        <button class="trade-delete-btn text-danger hover:underline" data-id="${t.id}" data-info="${escapeHtml(t.代码 || '')} ${formatDateForInput(t.日期)}">删除</button>
                    </td>
                `;
                tbody.appendChild(tr);
            });

            tbody.querySelectorAll('.trade-copy-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    try {
                        const res = await getTrade(btn.dataset.id);
                        if (res.success && res.data) {
                            showTradeModal('copy', res.data);
                        } else {
                            alert('获取记录详情失败');
                        }
                    } catch (e) { alert('获取记录详情失败: ' + e.message); }
                });
            });
            tbody.querySelectorAll('.trade-edit-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    try {
                        const res = await getTrade(btn.dataset.id);
                        if (res.success && res.data) {
                            showTradeModal('edit', res.data);
                        } else {
                            alert('获取记录详情失败');
                        }
                    } catch (e) { alert('获取记录详情失败: ' + e.message); }
                });
            });
            tbody.querySelectorAll('.trade-delete-btn').forEach(btn => {
                btn.addEventListener('click', () => showTradeDeleteConfirm(btn.dataset.id, btn.dataset.info));
            });

            updatePagination('tradePagination', currentTradePage, tradePageSize, tradeTotal);
        }

        function escapeHtml(str) {
            if (!str) return '';
            const div = document.createElement('div');
            div.textContent = str;
            return div.innerHTML;
        }

        function formatNum(val) {
            if (val === null || val === undefined || val === '') return '';
            const n = parseFloat(val);
            if (isNaN(n)) return val;
            return n.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 4 });
        }

        function showTradeDeleteConfirm(id, info) {
            tradeDeleteTarget = id;
            showDeleteConfirm(`确定要删除交易记录 "${info}" 吗？此操作不可撤销。`, async function() {
                if (!tradeDeleteTarget) return;
                try {
                    await deleteTrade(tradeDeleteTarget);
                    tradeDeleteTarget = null;
                    tradeSortField = null;
                    tradeSortOrder = 'desc';
                    loadTrades();
                } catch (e) { alert('删除失败: ' + e.message); }
            });
        }

        // Event listeners
        document.getElementById('addTradeBtn').addEventListener('click', () => showTradeModal('create'));
        document.getElementById('cancelTradeBtn').addEventListener('click', hideTradeModal);
        document.getElementById('tradePortfolioType').addEventListener('change', updateSubtypeOptions);
        document.getElementById('tradeQuantity').addEventListener('input', computeTradeAmount);
        document.getElementById('tradePrice').addEventListener('input', computeTradeAmount);
        document.getElementById('tradeFee').addEventListener('focus', selectZeroFeeValue);
        document.getElementById('tradeFee').addEventListener('click', selectZeroFeeValue);
        document.getElementById('tradeFee').addEventListener('blur', evaluateFeeExpression);
        // 鼠标移出输入框即视为输入完成（部分用户不会点击别处，仅移开鼠标，此时不会触发 blur）
        document.getElementById('tradeFee').addEventListener('mouseleave', function() {
            if (document.activeElement === this) evaluateFeeExpression.call(this);
        });
        document.getElementById('tradeFee').addEventListener('keydown', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                evaluateFeeExpression.call(this);
            }
        });
        document.getElementById('tradeOperation').addEventListener('change', onTradeOperationChange);

        setupCodeNameBinding('tradeCode', 'tradeName', 'tradeCurrency');
        setupAccountHolderBinding();
        document.getElementById('searchTradeBtn').addEventListener('click', () => {
            currentTradePage = 0;
            useDefaultTrades = false;
            tradeSortField = null;
            tradeSortOrder = 'desc';
            loadTrades();
        });
        document.getElementById('resetTradeFilterBtn').addEventListener('click', () => {
            document.getElementById('filterAccount').value = '';
            document.getElementById('filterHolder').value = '';
            document.getElementById('filterKeyword').value = '';
            document.getElementById('filterOperation').value = '';
            document.getElementById('filterStartDate').value = '';
            document.getElementById('filterEndDate').value = '';
            currentTradePage = 0;
            useDefaultTrades = true;
            tradeSortField = null;
            tradeSortOrder = 'desc';
            loadTrades();
        });
        renderPagination('tradePagination');
        bindPaginationEvents('tradePagination', {
            onFirst: () => { if (currentTradePage > 0) { currentTradePage = 0; loadTrades(); } },
            onPrev: () => { if (currentTradePage > 0) { currentTradePage--; loadTrades(); } },
            onNext: () => { if ((currentTradePage + 1) * tradePageSize < tradeTotal) { currentTradePage++; loadTrades(); } },
            onLast: () => { const lp = Math.ceil(tradeTotal / tradePageSize) - 1; if (currentTradePage < lp) { currentTradePage = lp; loadTrades(); } },
            onPageSizeChange: (newSize) => { tradePageSize = newSize; currentTradePage = 0; loadTrades(); }
        });
        document.getElementById('tradeTableContainer').addEventListener('click', function(e) {
            const th = e.target.closest('.sortable-header');
            if (!th) return;
            const field = th.dataset.sort;
            if (tradeSortField === field) {
                tradeSortOrder = tradeSortOrder === 'desc' ? 'asc' : 'desc';
            } else {
                tradeSortField = field;
                tradeSortOrder = 'desc';
            }
            currentTradePage = 0;
            loadTrades();
        });


        document.getElementById('cancelTradeDuplicateBtn').addEventListener('click', hideTradeDuplicateModal);
        document.getElementById('confirmTradeDuplicateBtn').addEventListener('click', async function() {
            if (!pendingTradePayload) return;
            hideTradeDuplicateModal();
            try {
                await createTrade(pendingTradePayload);
                pendingTradePayload = null;
                hideTradeModal();
                tradeSortField = null;
                tradeSortOrder = 'desc';
                loadTrades();
            } catch (e) {
                const errorEl = document.getElementById('tradeFormError');
                errorEl.textContent = e.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        });

        document.getElementById('tradeForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            const errorEl = document.getElementById('tradeFormError');
            errorEl.classList.add('hidden');

            const editId = document.getElementById('editTradeId').value;
            const account = document.getElementById('tradeAccount').value.trim();
            const holder = document.getElementById('tradeHolder').value.trim();
            const code = document.getElementById('tradeCode').value.trim();
            const date = normalizeDateInput(document.getElementById('tradeDate').value);
            const operation = document.getElementById('tradeOperation').value;
            const quantity = parseFloat(document.getElementById('tradeQuantity').value);
            const price = parseFloat(document.getElementById('tradePrice').value);
            const amount = parseFloat(document.getElementById('tradeAmount').value);
            const fee = parseFloat(document.getElementById('tradeFee').value) || 0;
            const portfolioType = document.getElementById('tradePortfolioType').value;
            const portfolioSubtype = document.getElementById('tradePortfolioSubtype').value;
            const remark = document.getElementById('tradeRemark').value.trim();

            if (!account || !holder || !code || !date || !operation) {
                errorEl.textContent = '请填写所有必填字段';
                errorEl.classList.remove('hidden'); return;
            }
            if (operation !== '现金分红') {
                if (isNaN(quantity) || quantity < 0 || isNaN(price) || price < 0) {
                    errorEl.textContent = '数量和价格必须为非负数';
                    errorEl.classList.remove('hidden'); return;
                }
            } else {
                if (isNaN(amount) || amount <= 0) {
                    errorEl.textContent = '现金分红金额必须大于0';
                    errorEl.classList.remove('hidden'); return;
                }
            }
            if (!portfolioType || !portfolioSubtype) {
                errorEl.textContent = '请选择投资类型和投资子类型';
                errorEl.classList.remove('hidden'); return;
            }

            const calculatedAmount = parseFloat((quantity * price).toFixed(2));
            const payload = {
                account, holder, code, date, operation,
                amount: operation === '现金分红' ? amount : calculatedAmount,
                quantity: operation === '现金分红' ? null : quantity,
                price: operation === '现金分红' ? null : price,
                fee,
                portfolio_type: portfolioType,
                portfolio_subtype: portfolioSubtype,
                remark
            };

            try {
                if (editId) {
                    await updateTrade(editId, payload);
                    hideTradeModal();
                    tradeSortField = null;
                    tradeSortOrder = 'desc';
                    loadTrades();
                } else {
                    const dupResult = await checkDuplicateTrade(payload);
                    if (dupResult.success && dupResult.data.count > 0) {
                        pendingTradePayload = payload;
                        showTradeDuplicateModal(dupResult.data.duplicates);
                    } else {
                        await createTrade(payload);
                        hideTradeModal();
                        tradeSortField = null;
                        tradeSortOrder = 'desc';
                        loadTrades();
                    }
                }
            } catch (e) {
                errorEl.textContent = e.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        });

        // ==================== 页面入口（独立页面模式） ====================
        function initTradesPage() {
            setupAccountHolderBinding();
            setupCodeNameBinding('tradeCode', 'tradeName', 'tradeCurrency');
            // 统一的日期选择器（不限制交易日，支持手动输入）
            createDatePicker('#filterStartDate', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });
            createDatePicker('#filterEndDate', { restrictToTradeDates: false, allowInput: true, maxDate: 'today' });
            // 交易记录弹窗中的日期选择器（yyyy-mm-dd 格式，支持手动输入）
            window.tradeDatePicker = createDatePicker('#tradeDate', { restrictToTradeDates: false, allowInput: true });
            loadTrades();
        }

