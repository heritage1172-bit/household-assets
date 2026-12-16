        function updateTable(data) {
            const tableBody = document.getElementById('dataTableBody');
            const tableCount = document.getElementById('tableCount');
            const emptyState = document.getElementById('emptyState');
            const dataSection = document.getElementById('dataSection');

            // 清空表格内容
            tableBody.innerHTML = '';

            // 显示/隐藏空状态
            if (data.length === 0) {
                emptyState.classList.remove('hidden');
                tableCount.textContent = '0';
                return;
            } else {
                emptyState.classList.add('hidden');
                tableCount.textContent = data.length;
            }

            // 显示表格区域（如果之前隐藏的话）
            dataSection.classList.remove('hidden');

            // 遍历数据生成表格行
            data.forEach(item => {
                const row = document.createElement('tr');
                row.className = 'hover:bg-gray-50 transition-colors duration-150';

                // 表格列与数据字段的映射（根据HTML中的表头顺序）
                const fields = [
                    '账户',
                    '持有人',
                    '名称',
                    '年化收益率',
                    '累计收益',
                    '日收益',
                    '计算金额',
                    '币种'
                ];

                // 为每个字段创建单元格
                fields.forEach(field => {
                    const cell = document.createElement('td');
                    cell.className = 'px-4 py-3 whitespace-nowrap text-sm text-gray-900';

                    // 格式化数据（根据字段类型处理）
                    let value = item[field] !== undefined ? item[field] : '';

                    // 特殊字段格式化
                    if (field === '年化收益率') {
                        // 收益率显示为百分比，保留2位小数
                        cell.textContent = value ? `${Number(value).toFixed(1)}%` : '0.0%';
                        // 收益为正绿色，为负红色
                        cell.className += value > 0 ? ' text-red-600' : (value < 0 ? ' text-green-600' : '');
                    } else if (field === '币种') {
                        // 币种直接显示
                        cell.textContent = value || '-';
                    } else if (['累计收益', '日收益', '计算金额'].includes(field)) {
                        // 金额字段格式化
                        cell.textContent = value ? `${Number(value).toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}` : '0';
                        // 收益为正绿色，为负红色（计算金额不特殊着色）
                        if (field !== '计算金额') {
                            cell.className += value > 0 ? ' text-red-600' : (value < 0 ? ' text-green-600' : '');
                        }
                    } else {
                        // 其他字段直接显示
                        cell.textContent = value;
                    }

                    row.appendChild(cell);
                });

                tableBody.appendChild(row);
            });
        }
        /**
         * 格式化数字为千分位格式
         * @param {Number} num - 需要格式化的数字
         * @param {Number} fractionDigits - 保留的小数位数（默认2位）
         * @returns {String} 格式化后的数字字符串
         */
        function formatNumber(num, fractionDigits = 2) { // 新增fractionDigits参数，默认2位
            if (typeof num !== 'number') return '0';
            return num.toLocaleString('zh-CN', {
                minimumFractionDigits: fractionDigits, // 最小小数位 = 传入的位数
                maximumFractionDigits: fractionDigits  // 最大小数位 = 传入的位数（确保无多余小数）
            });
        }

        /**
* 更新统计数据卡片显示
* @param {Object} stats - 包含统计信息的对象
*/

        function updateStatistics(stats, prefix = '', currency = window.currentCurrency) {
            // 显示统计区域（如果之前隐藏的话）
            const sectionId = prefix === 'detail_' ? 'detailStatisticsSection' : 'statisticsSection';
            document.getElementById(sectionId).classList.remove('hidden');

            const isLocalCurrency = currency === '本币';
            const statIds = prefix === 'detail_'
                ? ['total_amount', 'daily_profit_sum', 'daily_return_rate', 'holding_profit']
                : ['total_amount', 'daily_profit_sum', 'daily_return_rate', 'holding_profit', 'total_income'];

            // 更新总记录数
            document.getElementById(`${prefix}total_records`).textContent = stats.total_records || 0;

            if (isLocalCurrency) {
                // 隐藏单一汇总数字
                statIds.forEach(id => {
                    document.getElementById(`${prefix}${id}`).classList.add('hidden');
                });
                // 显示按币种分组
                renderCurrencyStats('total_amount', stats.currency_stats, 'total_amount', false, prefix);
                renderCurrencyStats('daily_profit_sum', stats.currency_stats, 'daily_profit', false, prefix);
                renderCurrencyStats('daily_return_rate', stats.currency_stats, 'daily_return_rate', true, prefix);
                renderCurrencyStats('holding_profit', stats.currency_stats, 'holding_profit', false, prefix);
                if (prefix !== 'detail_') {
                    renderCurrencyStats('total_income', stats.currency_stats, 'total_income', false, prefix);
                }
            } else {
                // 显示单一汇总数字
                statIds.forEach(id => {
                    document.getElementById(`${prefix}${id}`).classList.remove('hidden');
                });
                // 隐藏按币种分组
                hideCurrencyStats(prefix);

                document.getElementById(`${prefix}total_amount`).textContent = stats.total_amount ? `¥${formatNumber(stats.total_amount, 0)}` : '¥0';
                document.getElementById(`${prefix}daily_profit_sum`).textContent = stats.daily_profit_sum ? `¥${formatNumber(stats.daily_profit_sum, 0)}` : '¥0';
                document.getElementById(`${prefix}daily_return_rate`).textContent = stats.daily_return_rate ? `${stats.daily_return_rate.toFixed(2)}%` : '0.00%';
                document.getElementById(`${prefix}holding_profit`).textContent = stats.holding_profit ? `¥${formatNumber(stats.holding_profit, 0)}` : '¥0';
                if (prefix !== 'detail_') {
                    document.getElementById(`${prefix}total_income`).textContent = stats.total_income ? `¥${formatNumber(stats.total_income, 0)}` : '¥0';
                }
            }
        }

        function renderCurrencyStats(elementId, currencyStats, field, isPercent, prefix = '') {
            const container = document.getElementById(`${prefix}${elementId}_by_currency`);
            if (!container) return;
            container.classList.remove('hidden');
            container.innerHTML = '';
            if (!currencyStats) return;

            const currencySymbols = {
                '人民币': '¥',
                '美元': '$',
                '港币': 'HK$',
                '港元': 'HK$',
            };

            const currencyOrder = ['人民币', '美元', '港币', '港元'];
            const remainingCurrencies = Object.keys(currencyStats).filter(currency => !currencyOrder.includes(currency));
            [...currencyOrder, ...remainingCurrencies.sort((a, b) => a.localeCompare(b, 'zh-CN'))].forEach(currency => {
                const values = currencyStats[currency];
                if (!values) return;
                const symbol = currencySymbols[currency] || '';
                const value = values[field];
                const row = document.createElement('div');
                row.className = 'flex justify-between items-center text-sm';
                const label = document.createElement('span');
                label.className = 'text-gray-500';
                label.textContent = currency;
                const amount = document.createElement('span');
                if (isPercent) {
                    amount.className = 'font-medium text-gray-900';
                    amount.textContent = `${Number(value).toFixed(2)}%`;
                } else {
                    const num = Number(value);
                    const colorClass = num > 0 ? 'text-red-600' : (num < 0 ? 'text-green-600' : 'text-gray-900');
                    amount.className = `font-medium ${colorClass}`;
                    amount.textContent = `${symbol}${formatNumber(num, 0)}`;
                }
                row.appendChild(label);
                row.appendChild(amount);
                container.appendChild(row);
            });
        }

        function hideCurrencyStats(prefix = '') {
            ['total_amount', 'daily_profit_sum', 'daily_return_rate', 'holding_profit', 'total_income'].forEach(id => {
                const el = document.getElementById(`${prefix}${id}_by_currency`);
                if (el) el.classList.add('hidden');
            });
        }
        
        // 修改搜索按钮点击事件处理函数，添加组合类型筛选逻辑
        async function searchData() {
            const date = document.getElementById('dateFilter').value;
            const account = document.getElementById('accountFilter').value;
            const holder = document.getElementById('holderFilter').value;
            const portfolioType = document.getElementById('portfolioTypeFilter').value;
            const portfolioSubtype = document.getElementById('portfolioSubtypeFilter').value;
            const currencyFilter = document.getElementById('currencyFilter').value;

            if (!date) {
                alert('请选择日期');
                return;
            }

            try {
                showLoading();

                // 调用API获取数据（后端已支持投资类型和投资子类型筛选）
                const requestBody = { date, account, holder };
                if (portfolioType) {
                    requestBody.portfolioType = portfolioType;
                }
                if (portfolioSubtype) {
                    requestBody.portfolioSubtype = portfolioSubtype;
                }
                // 使用当前币种
                if (window.currentCurrency) {
                    requestBody.currency = window.currentCurrency;
                }
                // 币种筛选
                if (currencyFilter) {
                    requestBody.currencyFilter = currencyFilter;
                }
                const response = await fetchWithErrorHandling('/api/data', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(requestBody)
                });

                const result = await parseResponse(response);
                if (result.success) {
                    allData = result.data || [];
                    window.backendStatistics = result.statistics || {};
                    console.log('[DEBUG] 后端返回 statistics:', JSON.stringify(result.statistics));
                    console.log('[DEBUG] 后端返回 total_income:', result.statistics?.total_income);
                    let filteredData = [...allData];

                    // 再应用其他筛选条件（账户和持有人在后端已筛选，这里保留前端二次筛选作为保险）
                    if (account) {
                        filteredData = filteredData.filter(item => item.账户 === account);
                    }
                    if (holder) {
                        filteredData = filteredData.filter(item => item.持有人 === holder);
                    }

                    // 将筛选后的结果赋值给”当前有效数据”
                    // 确保排序已初始化（容错：即使初始 setup 失败也能正常工作）
                    if (!sortingInitialized) {
                        console.warn('[排序] 排序未初始化，在 searchData 中补救');
                        setupTableSorting();
                    }
                    currentFilteredData = applyCurrentSorting(filteredData);
                    updateTable(currentFilteredData);
                    updateSortIndicators(); // 确保数据展示后排序箭头可见
                    const stats = calculateStatistics(currentFilteredData, window.backendStatistics);
                    // 保存到全局变量，供排序时复用
                    window.currentStats = stats;
                    updateStatistics(window.currentStats); // 用全局stats更新
                    hideLoading();
                } else {
                    showError(result.message || '获取数据失败');
                }
            } catch (error) {
                console.error('搜索错误:', error);
                showError('网络错误，请检查连接');
            }

            /**
            * 从数据数组中计算统计指标
            * @param {Array} data - 筛选后的数据集数组
            * @returns {Object} 包含所有统计指标的对象
            */
            function calculateStatistics(data, statistics) {
                const stats = {
                    total_records: 0,        // 总记录数
                    total_amount: 0,         // 持仓金额（累加“计算金额”）
                    daily_profit_sum: 0,     // 日收益总和（累加“日收益”）
                    daily_return_rate: 0,    // 日收益率（日收益总和 / 持仓金额 * 100）
                    holding_profit: 0,       // 持仓收益
                    total_income: 0          // 累计收益
                };

                if (!data || data.length === 0) {
                    // 即使无数据，也从后端statistics取total_income
                    stats.total_income = Number(statistics?.total_income) || 0;
                    return stats;
                }

                // 1. 总记录数 = 数组长度
                stats.total_records = data.length;

                // 2. 遍历数据，累加核心字段
                data.forEach(item => {
                    // 持仓金额：累加“计算金额”
                    const calculateAmount = Number(item['计算金额']) || 0;
                    stats.total_amount += calculateAmount;

                    // 日收益总和：累加“日收益”（累计收益需复用此值）
                    const dailyProfit = Number(item['日收益']) || 0;
                    stats.daily_profit_sum += dailyProfit;

                    // 持仓收益总和：累加“累计收益”字段（仅用于持仓收益统计，与累计收益无关）
                    const positionProfit = Number(item['累计收益']) || 0;
                    stats.holding_profit += positionProfit;
                });

                // 3. 日收益率计算（分母=持仓金额-日收益，与后端一致）
                const denominator = stats.total_amount - stats.daily_profit_sum;
                if (denominator !== 0) {
                    stats.daily_return_rate = Number(((stats.daily_profit_sum / denominator) * 100).toFixed(2));
                }


                // 累计收益
                stats.total_income = Number(statistics?.total_income) || 0;
                stats.currency_stats = statistics?.currency_stats || {};
                console.log('[DEBUG] calculateStatistics total_income:', stats.total_income, 'from statistics.total_income:', statistics?.total_income);

                return stats;
            }
        
        }

        /**
         * 重置所有筛选条件
         */
        async function resetFilters() {
            document.getElementById('statisticsSection').classList.add('hidden');
            document.getElementById('dataSection').classList.add('hidden');
            document.getElementById('emptyState').classList.add('hidden');
            currentFilteredData = [];

            const latestDate = window.latestAvailableDate || '';
            document.getElementById('portfolioTypeFilter').value = '';
            document.getElementById('portfolioSubtypeFilter').value = '';
            document.getElementById('accountFilter').value = '';
            document.getElementById('holderFilter').value = '';
            document.getElementById('currencyFilter').value = '';

            window.currentCurrency = '人民币';
            updateCurrencyButtonStyle('人民币');

            document.getElementById('dateFilter').value = latestDate;
            if (window.datePicker && latestDate) {
                window.datePicker.setDate(latestDate, false);
            }

            if (latestDate) {
                await getFiltersByDate(latestDate, '', '', '');
            } else {
                populateDropdowns(originalDropdownData);
            }

            currentSortRule = getDefaultSortRule();
            updateSortIndicators();

            document.getElementById('dataTableBody').innerHTML = '';
            document.getElementById('total_records').textContent = '0';
            document.getElementById('total_amount').textContent = '¥0';
            document.getElementById('daily_profit_sum').textContent = '¥0';
            document.getElementById('holding_profit').textContent = '¥0';
            document.getElementById('tableCount').textContent = '0';
            document.getElementById('daily_return_rate').textContent = '0%';
            document.getElementById('total_income').textContent = '¥0';
        }
        /**
         * 更新币种按钮样式
         */
        function updateCurrencyButtonStyle(currency) {
            const rmbBtn = document.getElementById('rmbBtn');
            const localCurrencyBtn = document.getElementById('localCurrencyBtn');

            if (currency === '人民币') {
                rmbBtn.classList.add('bg-primary', 'text-white', 'shadow-sm');
                rmbBtn.classList.remove('text-gray-500', 'hover:text-gray-700', 'hover:bg-gray-200/50');
                localCurrencyBtn.classList.remove('bg-primary', 'text-white', 'shadow-sm');
                localCurrencyBtn.classList.add('text-gray-500', 'hover:text-gray-700', 'hover:bg-gray-200/50');
            } else {
                localCurrencyBtn.classList.add('bg-primary', 'text-white', 'shadow-sm');
                localCurrencyBtn.classList.remove('text-gray-500', 'hover:text-gray-700', 'hover:bg-gray-200/50');
                rmbBtn.classList.remove('bg-primary', 'text-white', 'shadow-sm');
                rmbBtn.classList.add('text-gray-500', 'hover:text-gray-700', 'hover:bg-gray-200/50');
            }
        }
        function restoreDropdownValue(selectId, value) {
            if (!value) return;

            const select = document.getElementById(selectId);
            if ([...select.options].some(option => option.value === value)) {
                select.value = value;
            }
        }

        /**
         * 根据当前币种重新加载数据
         */
        async function reloadDataWithCurrency() {
            const date = document.getElementById('dateFilter').value;
            const portfolioType = document.getElementById('portfolioTypeFilter').value;
            const portfolioSubtype = document.getElementById('portfolioSubtypeFilter').value;
            const currentAccount = document.getElementById('accountFilter').value;
            const currentHolder = document.getElementById('holderFilter').value;
            const currentCurrencyFilter = document.getElementById('currencyFilter').value;

            if (date) {
                await getFiltersByDate(date, portfolioType, portfolioSubtype, window.currentCurrency);
                restoreDropdownValue('accountFilter', currentAccount);
                restoreDropdownValue('holderFilter', currentHolder);
                restoreDropdownValue('currencyFilter', currentCurrencyFilter);
            }

            if (currentFilteredData && currentFilteredData.length > 0) {
                searchData();
            }
        }

        /**
         * 设置表格排序功能
         */

        /**
         * 持仓查询页面独立初始化入口
         * 由 holdings.html 内联脚本在 DOMContentLoaded 后调用
         */
        function initHoldingsPage() {
            window.currentCurrency = '人民币';
            detectApiBaseUrl();

            // 优化：/api/init 已包含 available_dates，无需并行请求 /api/available-dates
            fetchWithErrorHandling('/api/init').then(parseResponse).then(async function (initData) {
                if (!initData.success) throw new Error(initData.message || '初始化数据失败');

                var fullInitData = {
                    accounts: initData.data.accounts || [],
                    holders: initData.data.holders || [],
                    names: initData.data.names || [],
                    currencies: initData.data.currencies || [],
                    portfolio_types: initData.data.portfolio_types || [],
                    portfolio_subtypes: initData.data.portfolio_subtypes || []
                };
                window.latestAvailableDate = initData.data.max_date || '';
                var availableDates = initData.data.available_dates || [];

                // 初始只填充非日期依赖的下拉框（投资类型/子类型/币种/名称），账户和持有人留空
                // 避免显示数据库中的所有账户，等下通过 getFiltersByDate 按选定日期填充
                populateDropdowns({
                    accounts: [],
                    holders: [],
                    names: fullInitData.names,
                    currencies: fullInitData.currencies,
                    portfolio_types: fullInitData.portfolio_types,
                    portfolio_subtypes: fullInitData.portfolio_subtypes
                });
                // populateDropdowns 会覆盖 originalDropdownData，恢复完整数据作为 getFiltersByDate 失败时的回退
                originalDropdownData = fullInitData;

                // 使用统一的日期选择器（交易日限制模式）
                createDatePicker('#dateFilter', {
                    restrictToTradeDates: true,
                    availableDates: availableDates,
                    defaultDate: window.latestAvailableDate,
                    onChange: function (dateStr) {
                        if (dateStr) {
                            getFiltersByDate(dateStr, '', '', window.currentCurrency).then(function () {
                                searchData();
                            });
                        }
                    }
                });

                setupEventListeners();

                // 按当前选定日期加载账户和持有人
                var currentDate = document.getElementById('dateFilter').value;
                if (currentDate) {
                    await getFiltersByDate(currentDate, '', '', window.currentCurrency);
                }
                if (typeof searchData === 'function') {
                    searchData();
                }
            }).catch(function (error) {
                console.error('持仓查询初始化错误:', error);
                var errorEl = document.getElementById('errorState');
                var errorMsg = document.getElementById('errorMessage');
                if (errorEl) errorEl.classList.remove('hidden');
                if (errorMsg) errorMsg.textContent = error.message || '网络错误，请检查连接';
            });
        }
