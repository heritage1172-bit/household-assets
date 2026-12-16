/**
 * dashboard-detail-table.js — 明细查询页面表格渲染、排序与分页
 *
 * 从 dashboard-holdings.js 拆分，仅供 transactions.html 引用。
 * 依赖：dashboard.js（全局变量）、dashboard-sorting.js（compareSortValues）、
 *       dashboard-detail.js（searchDetailData / refreshDetailFilterOptions / clearDetailCodeNameFilters）
 */

        function formatDetailCellValue(field, value) {
            const isEmpty = value === undefined || value === null || value === '';
            if (field === '年化收益率') {
                return isEmpty ? '0.0%' : `${Number(value).toFixed(1)}%`;
            }
            if (['累计收益', '日收益', '计算金额'].includes(field)) {
                return isEmpty ? '0' : Number(value).toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 0 });
            }
            if (['数量', '净值', '计算净值'].includes(field)) {
                const numVal = Number(value);
                if (!isEmpty && !isNaN(numVal)) {
                    return numVal.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 4 });
                }
                return '-';
            }
            return isEmpty ? '-' : value;
        }

        function updateDetailTable(data) {
            const tableBody = document.getElementById('detailDataTableBody');
            const tableCount = document.getElementById('detailTableCount');
            const emptyState = document.getElementById('detailEmptyState');
            const dataSection = document.getElementById('detailDataSection');
            const rows = Array.isArray(data) ? data : [];

            tableBody.innerHTML = '';
            if (tableCount) tableCount.textContent = rows.length;
            dataSection.classList.remove('hidden');

            if (rows.length === 0) {
                emptyState.classList.remove('hidden');
                return;
            }

            emptyState.classList.add('hidden');
            const fields = [
                '日期',
                '账户',
                '持有人',
                '名称',
                '数量',
                '净值',
                '计算净值',
                '投资类型',
                '投资子类型',
                '清仓次数',
                '年化收益率',
                '累计收益',
                '日收益',
                '计算金额',
                '币种'
            ];

            rows.forEach(item => {
                const row = document.createElement('tr');
                row.className = 'hover:bg-gray-50 transition-colors duration-150';

                fields.forEach(field => {
                    const cell = document.createElement('td');
                    const value = item[field];
                    cell.className = 'px-1 py-1 text-sm text-gray-900 truncate';
                    cell.textContent = formatDetailCellValue(field, value);
                    if (value !== undefined && value !== null && value !== '') {
                        cell.title = value;
                    }

                    if (field === '年化收益率' || ['累计收益', '日收益'].includes(field)) {
                        const numericValue = Number(value) || 0;
                        cell.className += numericValue > 0 ? ' text-red-600' : (numericValue < 0 ? ' text-green-600' : '');
                    }

                    row.appendChild(cell);
                });

                tableBody.appendChild(row);
            });
        }

        function updateDetailPagination(pagination) {
            const normalizedPagination = pagination || {};
            detailCurrentPage = normalizedPagination.page || detailCurrentPage;
            detailTotalPages = normalizedPagination.totalPages || 0;
            detailTotalRecords = normalizedPagination.totalRecords || 0;

            const controls = document.getElementById('detailPaginationControls');
            const pageInfo = document.getElementById('detailPageInfo');
            const paginationInfo = document.getElementById('detailPaginationInfo');
            const tableCount = document.getElementById('detailTableCount');
            const firstBtn = document.getElementById('detailFirstPageBtn');
            const prevBtn = document.getElementById('detailPrevPageBtn');
            const nextBtn = document.getElementById('detailNextPageBtn');
            const lastBtn = document.getElementById('detailLastPageBtn');

            const start = detailTotalRecords ? (detailCurrentPage - 1) * detailPageSize + 1 : 0;
            const end = Math.min(detailCurrentPage * detailPageSize, detailTotalRecords);

            if (paginationInfo) paginationInfo.textContent = detailTotalRecords ? `显示 ${start}-${end} / 共 ${detailTotalRecords} 条` : '0 条记录';
            if (tableCount) tableCount.textContent = end - start + 1;

            // 更新筛选框中的总记录数
            const filterTotalRecords = document.getElementById('detailFilterTotalRecords');
            if (filterTotalRecords) {
                if (detailTotalRecords > 0) {
                    filterTotalRecords.classList.remove('hidden');
                    filterTotalRecords.querySelector('span').textContent = detailTotalRecords;
                } else {
                    filterTotalRecords.classList.add('hidden');
                }
            }
            if (pageInfo) pageInfo.textContent = `第 ${detailTotalPages ? detailCurrentPage : 0} / ${detailTotalPages} 页`;
            if (controls) controls.classList.toggle('hidden', detailTotalPages <= 1);
            if (firstBtn) firstBtn.disabled = detailCurrentPage <= 1;
            if (prevBtn) prevBtn.disabled = detailCurrentPage <= 1;
            if (nextBtn) nextBtn.disabled = detailCurrentPage >= detailTotalPages;
            if (lastBtn) lastBtn.disabled = detailCurrentPage >= detailTotalPages;
        }

        function updateDetailSortRuleForField(field) {
            if (detailCurrentSortRule.field === field) {
                detailCurrentSortRule.direction = detailCurrentSortRule.direction === 'desc' ? 'asc' : 'desc';
                return;
            }

            detailCurrentSortRule = { field, direction: 'desc' };
        }

        function updateDetailSortIndicators() {
            document.querySelectorAll('#mainContent .detail-sort-indicator').forEach(indicator => {
                indicator.textContent = '';
                indicator.classList.remove('active');
            });

            const indicator = document.querySelector(`#mainContent .resizable-th[data-field="${detailCurrentSortRule.field}"] .detail-sort-indicator`);
            if (!indicator) return;

            indicator.textContent = detailCurrentSortRule.direction === 'asc' ? '↑' : '↓';
            indicator.classList.add('active');
        }

        function applyDetailSorting(data) {
            const sortedData = [...data];
            sortedData.sort((a, b) => compareSortValues(
                a[detailCurrentSortRule.field],
                b[detailCurrentSortRule.field],
                detailCurrentSortRule.field,
                detailCurrentSortRule.direction
            ));
            return sortedData;
        }

        async function sortAndDisplayDetailData() {
            detailCurrentPage = 1;
            await searchDetailData();
        }

        function setupDetailTableSorting() {
            const headers = document.querySelectorAll('#mainContent .detail-sortable-header');

            headers.forEach(header => {
                header.addEventListener('click', async function () {
                    const th = this.closest('.resizable-th');
                    const field = th.dataset.field;

                    updateDetailSortRuleForField(field);
                    updateDetailSortIndicators();
                    await sortAndDisplayDetailData();
                });
            });

            updateDetailSortIndicators();
        }

        async function resetDetailFilters() {
            ['detailAccountFilter', 'detailHolderFilter', 'detailPortfolioTypeFilter', 'detailPortfolioSubtypeFilter'].forEach(id => {
                const el = document.getElementById(id);
                if (el) el.value = '';
            });
            var kwEl = document.getElementById('detailKeywordFilter');
            if (kwEl) kwEl.value = '';
            // 清空日期
            ['detailStartDateFilter', 'detailEndDateFilter'].forEach(function(id) {
                var el = document.getElementById(id);
                if (el) el.value = '';
            });
            if (window.detailStartDatePicker) window.detailStartDatePicker.clear();
            if (window.detailEndDatePicker) window.detailEndDatePicker.clear();

            detailCurrentFilteredData = [];
            window.detailCurrentStats = {};
            detailCurrentPage = 1;
            detailPageSize = DETAIL_DEFAULT_PAGE_SIZE;
            detailTotalPages = 0;
            detailTotalRecords = 0;
            detailCurrentCurrency = '人民币';
            detailCurrentSortRule = { ...DETAIL_DEFAULT_SORT_RULE };
            updateDetailCurrencyButtonStyle('人民币');
            updateDetailSortIndicators();

            document.getElementById('detailDataTableBody').innerHTML = '';
            const detailTableCount = document.getElementById('detailTableCount');
            if (detailTableCount) detailTableCount.textContent = '0';
            document.getElementById('detailPaginationInfo').textContent = '0 条记录';
            document.getElementById('detailPaginationControls').classList.add('hidden');
            document.getElementById('detailPageInfo').textContent = '第 0 / 0 页';
            const pageSizeSelect = document.getElementById('detailPageSizeSelect');
            if (pageSizeSelect) pageSizeSelect.value = String(DETAIL_DEFAULT_PAGE_SIZE);
            document.getElementById('detailDataSection').classList.add('hidden');
            document.getElementById('detailEmptyState').classList.add('hidden');
            document.getElementById('detailLoadingState').classList.add('hidden');
            document.getElementById('detailErrorState').classList.add('hidden');
            const filterTotalRecords = document.getElementById('detailFilterTotalRecords');
            if (filterTotalRecords) filterTotalRecords.classList.add('hidden');

            await refreshDetailFilterOptions();
        }

        function updateDetailCurrencyButtonStyle(currency) {
            const rmbBtn = document.getElementById('detailRmbBtn');
            const localCurrencyBtn = document.getElementById('detailLocalCurrencyBtn');
            if (!rmbBtn || !localCurrencyBtn) return;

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
