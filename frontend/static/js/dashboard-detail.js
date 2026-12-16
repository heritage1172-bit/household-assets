        function setupDetailEventListeners() {
            if (detailEventsInitialized) return;
            detailEventsInitialized = true;
            const detailSearchBtn = document.getElementById('detailSearchBtn');
            const detailResetBtn = document.getElementById('detailResetBtn');

            ['detailAccountFilter', 'detailHolderFilter', 'detailPortfolioTypeFilter', 'detailPortfolioSubtypeFilter'].forEach(id => {
                document.getElementById(id)?.addEventListener('change', async function () {
                    var kwEl = document.getElementById('detailKeywordFilter');
                    if (kwEl) kwEl.value = '';
                    await refreshDetailFilterOptions();
                });
            });

            if (detailSearchBtn) {
                detailSearchBtn.addEventListener('click', async function () {
                    detailCurrentPage = 1;
                    await searchDetailData();
                });
            }
            if (detailResetBtn) {
                detailResetBtn.addEventListener('click', resetDetailFilters);
            }

            const detailFirstPageBtn = document.getElementById('detailFirstPageBtn');
            const detailPrevPageBtn = document.getElementById('detailPrevPageBtn');
            const detailNextPageBtn = document.getElementById('detailNextPageBtn');
            const detailLastPageBtn = document.getElementById('detailLastPageBtn');
            const detailPageSizeSelect = document.getElementById('detailPageSizeSelect');
            const detailRmbBtn = document.getElementById('detailRmbBtn');
            const detailLocalCurrencyBtn = document.getElementById('detailLocalCurrencyBtn');
            detailFirstPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage <= 1) return;
                detailCurrentPage = 1;
                await searchDetailData();
            });
            detailPrevPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage <= 1) return;
                detailCurrentPage -= 1;
                await searchDetailData();
            });
            detailNextPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage >= detailTotalPages) return;
                detailCurrentPage += 1;
                await searchDetailData();
            });
            detailLastPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage >= detailTotalPages) return;
                detailCurrentPage = detailTotalPages;
                await searchDetailData();
            });
            detailPageSizeSelect?.addEventListener('change', async function () {
                detailPageSize = parseInt(this.value);
                detailCurrentPage = 1;
                await searchDetailData();
            });
            detailRmbBtn?.addEventListener('click', async function () {
                if (detailCurrentCurrency === '人民币') return;
                updateDetailCurrencyButtonStyle('人民币');
                detailCurrentCurrency = '人民币';
                detailCurrentPage = 1;
                await refreshDetailFilterOptions();
                await searchDetailData();
            });
            detailLocalCurrencyBtn?.addEventListener('click', async function () {
                if (detailCurrentCurrency === '本币') return;
                updateDetailCurrencyButtonStyle('本币');
                detailCurrentCurrency = '本币';
                detailCurrentPage = 1;
                await refreshDetailFilterOptions();
                await searchDetailData();
            });
            updateDetailCurrencyButtonStyle('人民币');

            setupDetailTableSorting();
        }
        function getDetailFilterValues() {
            const detailAccountFilter = document.getElementById('detailAccountFilter');
            const detailHolderFilter = document.getElementById('detailHolderFilter');
            const detailPortfolioTypeFilter = document.getElementById('detailPortfolioTypeFilter');
            const detailPortfolioSubtypeFilter = document.getElementById('detailPortfolioSubtypeFilter');
            const detailKeywordFilter = document.getElementById('detailKeywordFilter');
            const detailStartDateFilter = document.getElementById('detailStartDateFilter');
            const detailEndDateFilter = document.getElementById('detailEndDateFilter');
            const filters = {
                account: detailAccountFilter?.value || '',
                holder: detailHolderFilter?.value || '',
                portfolioType: detailPortfolioTypeFilter?.value || '',
                portfolioSubtype: detailPortfolioSubtypeFilter?.value || '',
                currency: detailCurrentCurrency
            };
            const startDate = detailStartDateFilter?.value || '';
            const endDate = detailEndDateFilter?.value || '';
            if (startDate) {
                filters.start_date = startDate;
            }
            if (endDate) {
                filters.end_date = endDate;
            }
            const keywordValue = detailKeywordFilter?.value.trim() || '';
            if (keywordValue) {
                filters.keyword = keywordValue;
            }

            filters.page = detailCurrentPage;
            filters.pageSize = detailPageSize;
            filters.sortField = detailCurrentSortRule.field;
            filters.sortDirection = detailCurrentSortRule.direction;

            return filters;
        }

        function fillSelectOptions(selectId, values, allLabel) {
            const select = document.getElementById(selectId);
            if (!select) return;

            const currentValue = select.value;
            const normalizedValues = Array.isArray(values) ? values : [];
            select.innerHTML = '';

            const allOption = document.createElement('option');
            allOption.value = '';
            allOption.textContent = allLabel;
            select.appendChild(allOption);

            normalizedValues.forEach(value => {
                const option = document.createElement('option');
                option.value = value;
                option.textContent = value;
                select.appendChild(option);
            });

            select.value = normalizedValues.includes(currentValue) ? currentValue : '';
        }

        function fillDatalist(listId, values) {
            const datalist = document.getElementById(listId);
            if (!datalist) return;

            datalist.innerHTML = '';
            (Array.isArray(values) ? values : []).forEach(value => {
                const option = document.createElement('option');
                option.value = value;
                datalist.appendChild(option);
            });
        }

        function populateDetailFilterOptions(options) {
            const normalizedOptions = options || {};
            detailCodeNamePairs = normalizedOptions.code_name_map || [];

            fillSelectOptions('detailAccountFilter', normalizedOptions.accounts || [], '全部账户');
            fillSelectOptions('detailHolderFilter', normalizedOptions.holders || [], '全部持有人');
            fillSelectOptions('detailPortfolioTypeFilter', normalizedOptions.portfolio_types || [], '全部类型');
            fillSelectOptions('detailPortfolioSubtypeFilter', normalizedOptions.portfolio_subtypes || [], '全部子类型');
            // 合并代码和名称到关键词 datalist
            var codes = detailCodeNamePairs.map(function(pair) { return pair.code; });
            var names = detailCodeNamePairs.map(function(pair) { return pair.name; });
            var keywordOptions = [...new Set(codes.concat(names))];
            fillDatalist('detailKeywordList', keywordOptions);
        }

        async function refreshDetailFilterOptions() {
            try {
                const response = await fetchWithErrorHandling('/api/detail-filter-options', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(getDetailFilterValues())
                });
                const data = await parseResponse(response);

                if (data.success) {
                    populateDetailFilterOptions(data.data);
                } else {
                    showNotification(data.message || '获取明细筛选条件失败', 'error');
                }
            } catch (error) {
                console.error('获取明细筛选条件错误:', error);
                showNotification('获取明细筛选条件失败，请重试', 'error');
            }
        }

        async function searchDetailData() {
            try {
                showDetailLoading();
                const response = await fetchWithErrorHandling('/api/detail-data', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(getDetailFilterValues())
                });
                const result = await parseResponse(response);

                if (result.success) {
                    detailCurrentFilteredData = result.data || [];
                    window.detailCurrentStats = result.statistics || {};
                    updateDetailPagination(result.pagination || {});
                    updateDetailTable(detailCurrentFilteredData);
                    hideDetailLoading();
                } else {
                    showDetailError(result.message || '明细查询失败');
                }
            } catch (error) {
                console.error('明细查询错误:', error);
                showDetailError(error.message || '明细查询失败，请重试');
            }
        }

        /**
        * 更新表格数据
        * @param {Array} data - 筛选后的数据集
        */

        /**
         * 明细查询页面独立初始化入口
         * 由 transactions.html 内联脚本在 DOMContentLoaded 后调用
         */
        function initDetailPage() {
            window.detailCurrentCurrency = '人民币';
            // 初始化日期选择器（不限制交易日，允许手动输入）
            window.detailStartDatePicker = createDatePicker('#detailStartDateFilter', {
                restrictToTradeDates: false,
                allowInput: true,
                maxDate: 'today'
            });
            window.detailEndDatePicker = createDatePicker('#detailEndDateFilter', {
                restrictToTradeDates: false,
                allowInput: true,
                maxDate: 'today'
            });
            // 立即绑定事件监听器，不等 init API 返回
            // 这样即使 /api/init 全表扫描慢，用户也能立刻点击"查询"
            setupDetailEventListeners();
            detectApiBaseUrl().then(function () {
                return fetchWithErrorHandling('/api/init');
            }).then(function (response) {
                return parseResponse(response);
            }).then(function (initData) {
                if (!initData.success) throw new Error(initData.message || '初始化数据失败');
                originalDropdownData = {
                    accounts: initData.data.accounts || [],
                    holders: initData.data.holders || [],
                    names: initData.data.names || [],
                    currencies: initData.data.currencies || [],
                    portfolio_types: initData.data.portfolio_types || [],
                    portfolio_subtypes: initData.data.portfolio_subtypes || []
                };
                detailFilterOptionsLoaded = true;
                // 直接从 init 数据填充筛选器，省去 /api/detail-filter-options 调用
                populateDetailFilterOptions(initData.data);
            }).catch(function (error) {
                console.error('明细查询初始化错误:', error);
                showNotification('筛选选项加载失败，可手动输入关键词查询', 'error');
            });
        }
