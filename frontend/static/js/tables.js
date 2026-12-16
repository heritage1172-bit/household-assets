/** Tables module — table rendering, sorting, resizing, statistics */
// Note: These functions are currently inline in holdings.html
// Full extraction planned for next iteration
const DEFAULT_SORT_RULE = { field: '日收益', direction: 'desc' };
let currentSortRule = getDefaultSortRule();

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
                    '计算金额'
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
                        cell.textContent = value ? `${(value).toFixed(1)}%` : '0.0%';
                        // 收益为正绿色，为负红色
                        cell.className += value > 0 ? ' text-red-600' : (value < 0 ? ' text-green-600' : ''); 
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

function formatNumber(num, fractionDigits = 2) { // 新增fractionDigits参数，默认2位
            if (typeof num !== 'number') return '0';
            return num.toLocaleString('zh-CN', {
                minimumFractionDigits: fractionDigits, // 最小小数位 = 传入的位数
                maximumFractionDigits: fractionDigits  // 最大小数位 = 传入的位数（确保无多余小数）
            });
        }

function updateStatistics(stats) {
            // 显示统计区域（如果之前隐藏的话）
            document.getElementById('statisticsSection').classList.remove('hidden');

            // 更新各个统计指标
            document.getElementById('total_records').textContent = stats.total_records || 0;
            document.getElementById('total_amount').textContent = stats.total_amount ? `¥${formatNumber(stats.total_amount, 0)}` : '¥0';
            document.getElementById('daily_profit_sum').textContent = stats.daily_profit_sum ? `¥${formatNumber(stats.daily_profit_sum, 0)}` : '¥0';
            document.getElementById('daily_return_rate').textContent = stats.daily_return_rate ? `${stats.daily_return_rate.toFixed(2)}%` : '0.00%';
            document.getElementById('holding_profit').textContent = stats.holding_profit ? `¥${formatNumber(stats.holding_profit, 0)}` : '¥0';
            document.getElementById('total_income').textContent = stats.total_income ? `¥${formatNumber(stats.total_income, 0)}` : '¥0';
        }

function setupTableResizing() {
            const table = document.querySelector('.resizable-table');
            const handles = document.querySelectorAll('.resize-handle');

            handles.forEach(handle => {
                let startX, startWidth, column;

                handle.addEventListener('mousedown', function (e) {
                    column = this.parentElement;
                    startX = e.pageX;
                    startWidth = column.offsetWidth;

                    // 添加事件监听器
                    document.addEventListener('mousemove', resize);
                    document.addEventListener('mouseup', stopResize);

                    // 防止选择文本
                    e.preventDefault();
                });

                function resize(e) {
                    const width = startWidth + (e.pageX - startX);
                    if (width > 50) { // 最小宽度限制
                        column.style.width = `${width}px`;
                        column.style.minWidth = `${width}px`;
                    }
                }

                function stopResize() {
                    // 移除事件监听器
                    document.removeEventListener('mousemove', resize);
                    document.removeEventListener('mouseup', stopResize);
                }
            });
        }

function setupTableSorting() {
            const table = document.querySelector('#mainContent .resizable-table');

            if (!table) {
                console.warn('[排序] 未找到持仓查询表格，跳过排序初始化');
                return;
            }

            const thead = table.querySelector('thead');
            if (!thead) {
                console.warn('[排序] 未找到表头，跳过排序初始化');
                return;
            }

            thead.addEventListener('click', function (e) {
                const header = e.target.closest('.sortable-header');
                if (!header) return;

                const th = header.closest('.resizable-th');
                if (!th || !th.dataset.field) return;

                const field = th.dataset.field;
                console.log('[排序] 点击表头:', field);
                updateSortRuleForField(field);
                updateSortIndicators();
                sortAndDisplayData();
            });

            console.log('[排序] 表头排序已初始化（事件委托模式），默认排序:', currentSortRule.field, currentSortRule.direction);
            updateSortIndicators();
        }

function getDefaultSortRule() {
            return { ...DEFAULT_SORT_RULE };
        }

function updateSortRuleForField(field) {
            if (currentSortRule.field === field) {
                currentSortRule.direction = currentSortRule.direction === 'desc' ? 'asc' : 'desc';
                return;
            }

            currentSortRule = { field, direction: 'desc' };
        }

function updateSortIndicators() {
            document.querySelectorAll('#mainContent .sort-indicator').forEach(indicator => {
                indicator.textContent = '';
                indicator.classList.remove('active');
            });

            const indicator = document.querySelector(`#mainContent .resizable-th[data-field="${currentSortRule.field}"] .sort-indicator`);
            if (!indicator) {
                console.warn('[排序] 未找到排序指示器元素:', currentSortRule.field);
                return;
            }

            const arrow = currentSortRule.direction === 'asc' ? '↑' : '↓';
            indicator.textContent = arrow;
            indicator.classList.add('active');
            console.log('[排序] 箭头已更新:', currentSortRule.field, arrow);
        }

function compareSortValues(valueA, valueB, field, direction) {
            const NUMERIC_FIELDS = ['年化收益率', '累计收益', '日收益', '计算金额'];
            let result;

            if (NUMERIC_FIELDS.includes(field)) {
                const numA = Number(valueA) || 0;
                const numB = Number(valueB) || 0;
                result = numA - numB;
            } else if (field === '日期') {
                result = new Date(valueA) - new Date(valueB);
            } else {
                const strA = String(valueA || '').toLowerCase();
                const strB = String(valueB || '').toLowerCase();
                result = strA.localeCompare(strB);
            }

            return direction === 'asc' ? result : -result;
        }

function applyCurrentSorting(data) {
            const sortedData = [...data];

            sortedData.sort((a, b) => {
                return compareSortValues(
                    a[currentSortRule.field],
                    b[currentSortRule.field],
                    currentSortRule.field,
                    currentSortRule.direction
                );
            });

            return sortedData;
        }

function sortAndDisplayData() {
            // 基于”当前有效数据”排序，而非原始allData
            if (!currentFilteredData || currentFilteredData.length === 0) return;

            currentFilteredData = applyCurrentSorting(currentFilteredData);

            // 用排序后的结果更新表格和统计
            updateTable(currentFilteredData);
            updateSortIndicators();
            // 2. 统计卡片直接复用全局保存的currentStats（不重新计算）
            // 确保currentStats已存在，不存在则用默认值
            updateStatistics(window.currentStats || {
                total_records: 0,
                total_amount: 0,
                daily_profit_sum: 0,
                daily_return_rate: 0,
                holding_profit: 0,
                total_income: 0
            });
        }

