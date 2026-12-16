        function setupTableSorting() {
            const table = document.querySelector('#mainContent .resizable-table');

            if (!table) {
                console.warn('[排序] 未找到持仓查询表格，跳过排序初始化');
                return;
            }

            // 事件委托：在 <thead> 上统一处理表头点击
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
            sortingInitialized = true;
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
            // 清除所有持仓查询的排序指示器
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
            const NUMERIC_FIELDS = ['年化收益率', '累计收益', '日收益', '计算金额', '数量', '净值', '计算净值'];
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

        /**
         * 排序并显示数据
         */
        function sortAndDisplayData() {
            if (!currentFilteredData || currentFilteredData.length === 0) return;

            currentFilteredData = applyCurrentSorting(currentFilteredData);
            updateTable(currentFilteredData);
            updateSortIndicators();
            updateStatistics(window.currentStats || {
                total_records: 0,
                total_amount: 0,
                daily_profit_sum: 0,
                daily_return_rate: 0,
                holding_profit: 0,
                total_income: 0
            });
        }

        /**
         * 带错误处理的fetch请求
         */
