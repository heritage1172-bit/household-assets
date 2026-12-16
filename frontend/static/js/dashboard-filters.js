        function populateDropdowns(data) {
            // 保存原始数据
            originalDropdownData.accounts = [...data.accounts];
            originalDropdownData.holders = [...data.holders];
            originalDropdownData.names = [...data.names];
            originalDropdownData.currencies = [...(data.currencies || [])];
            originalDropdownData.portfolio_types = [...(data.portfolio_types || [])];
            originalDropdownData.portfolio_subtypes = [...(data.portfolio_subtypes || [])];

            // 填充投资类型下拉框
            const portfolioTypeSelect = document.getElementById('portfolioTypeFilter');
            const savedPortfolioType = portfolioTypeSelect.value;
            portfolioTypeSelect.innerHTML = '<option value="">全部类型</option>';
            if (data.portfolio_types && data.portfolio_types.length > 0) {
                data.portfolio_types.forEach(type => {
                    const option = document.createElement('option');
                    option.value = type;
                    option.textContent = type;
                    portfolioTypeSelect.appendChild(option);
                });
            }
            portfolioTypeSelect.value = savedPortfolioType;

            // 填充投资子类型下拉框
            const portfolioSubtypeSelect = document.getElementById('portfolioSubtypeFilter');
            const savedPortfolioSubtype = portfolioSubtypeSelect.value;
            portfolioSubtypeSelect.innerHTML = '<option value="">全部子类型</option>';
            if (data.portfolio_subtypes && data.portfolio_subtypes.length > 0) {
                data.portfolio_subtypes.forEach(subtype => {
                    const option = document.createElement('option');
                    option.value = subtype;
                    option.textContent = subtype;
                    portfolioSubtypeSelect.appendChild(option);
                });
            }
            portfolioSubtypeSelect.value = savedPortfolioSubtype;

            // 填充账户下拉框
            const accountSelect = document.getElementById('accountFilter');
            accountSelect.innerHTML = '<option value="">全部账户</option>';
            if (data.accounts && data.accounts.length > 0) {
                data.accounts.forEach(account => {
                    const option = document.createElement('option');
                    option.value = account;
                    option.textContent = account;
                    accountSelect.appendChild(option);
                });
            }

            // 填充持有人下拉框
            const holderSelect = document.getElementById('holderFilter');
            holderSelect.innerHTML = '<option value="">全部持有人</option>';
            if (data.holders && data.holders.length > 0) {
                data.holders.forEach(holder => {
                    const option = document.createElement('option');
                    option.value = holder;
                    option.textContent = holder;
                    holderSelect.appendChild(option);
                });
            }

            // 填充币种下拉框
            const currencyFilterSelect = document.getElementById('currencyFilter');
            if (currencyFilterSelect) {
                currencyFilterSelect.innerHTML = '<option value="">全部币种</option>';
                if (data.currencies && data.currencies.length > 0) {
                    data.currencies.forEach(currency => {
                        const option = document.createElement('option');
                        option.value = currency;
                        option.textContent = currency;
                        currencyFilterSelect.appendChild(option);
                    });
                }
            }
        }

        /**
         * 根据选择的日期获取可用的筛选选项
         */
        async function getFiltersByDate(date, portfolioType = '', portfolioSubtype = '', currency = '') {
            if (!date) {
                // 如果未选择日期，重置为原始数据
                populateDropdowns(originalDropdownData);
                return;
            }

            try {
                // 禁用日期筛选器防止频繁请求
                const dateFilter = document.getElementById('dateFilter');
                dateFilter.disabled = true;

                const requestBody = { date };
                if (portfolioType) {
                    requestBody.portfolioType = portfolioType;
                }
                if (portfolioSubtype) {
                    requestBody.portfolioSubtype = portfolioSubtype;
                }
                if (currency) {
                    requestBody.currency = currency;
                }

                const response = await fetchWithErrorHandling('/api/filters-by-date', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(requestBody)
                });

                const data = await parseResponse(response);

                if (data.success) {
                    populateDropdowns(data.data);
                } else {
                    showNotification('获取筛选条件失败', 'error');
                    populateDropdowns(originalDropdownData);
                }
            } catch (error) {
                console.error('获取筛选条件错误:', error);
                showNotification('获取筛选条件失败，请重试', 'error');
                populateDropdowns(originalDropdownData);
            } finally {
                // 恢复状态
                const dateFilter = document.getElementById('dateFilter');
                dateFilter.disabled = false;
            }
        }

        /**
         * 绑定页面所有交互事件
         */
        function setupEventListeners() {
            if (eventsInitialized) return;
            eventsInitialized = true;
            console.log('设置事件监听器...');

            document.getElementById('searchBtn').addEventListener('click', searchData);

            // 组合类型筛选变化事件
            document.getElementById('portfolioTypeFilter').addEventListener('change', async function () {
                await filterAccountsByPortfolioType();
            });

            // 投资子类型筛选变化事件
            document.getElementById('portfolioSubtypeFilter').addEventListener('change', async function () {
                await filterAccountsByPortfolioSubtype();
            });

            // 重试按钮
            document.getElementById('retryBtn').addEventListener('click', function () {
                hideError();
                initializePage();
            });

            // 日期筛选变化时，更新其他筛选器选项
            document.getElementById('dateFilter').addEventListener('change', async function () {
                const selectedDate = this.value;
                const portfolioType = document.getElementById('portfolioTypeFilter').value;
                const portfolioSubtype = document.getElementById('portfolioSubtypeFilter').value;
                // 重置其他筛选器的选择
                document.getElementById('accountFilter').value = '';
                document.getElementById('holderFilter').value = '';

                // 只有选择了日期才加载筛选选项（同时考虑投资类型、投资子类型和币种）
                if (selectedDate) {
                    await getFiltersByDate(selectedDate, portfolioType, portfolioSubtype, window.currentCurrency);
                }
            });

            // 币种按钮事件监听
            document.getElementById('rmbBtn').addEventListener('click', async function() {
                if (window.currentCurrency === '人民币') return;

                // 更新按钮样式
                updateCurrencyButtonStyle('人民币');
                window.currentCurrency = '人民币';

                // 重新加载筛选选项和数据
                await reloadDataWithCurrency();
            });

            document.getElementById('localCurrencyBtn').addEventListener('click', async function() {
                if (window.currentCurrency === '本币') return;

                // 更新按钮样式
                updateCurrencyButtonStyle('本币');
                window.currentCurrency = '本币';

                // 本币模式按币种分别展示收益统计，无需额外的币种筛选
                // 重置币种筛选为"全部币种"，避免将人民币模式下的筛选条件带入
                document.getElementById('currencyFilter').value = '';

                // 重新加载筛选选项和数据
                await reloadDataWithCurrency();
            });

            // 初始化默认币种（人民币）
            updateCurrencyButtonStyle('人民币');
            window.currentCurrency = '人民币';

            setupTableSorting();

            // 新增：账户筛选变化事件
            document.getElementById('accountFilter').addEventListener('change', async function () {
                const selectedAccount = this.value;
                const holderSelect = document.getElementById('holderFilter');

                // 保存当前日期、投资类型、投资子类型和币种用于过滤
                const currentDate = document.getElementById('dateFilter').value;
                const portfolioType = document.getElementById('portfolioTypeFilter').value;
                const portfolioSubtype = document.getElementById('portfolioSubtypeFilter').value;

                // 如果未选择账户，恢复该日期下的所有持有人（考虑投资类型和币种）
                if (!selectedAccount) {
                    if (currentDate) {
                        // 调用已有的按日期获取筛选条件接口
                        await getFiltersByDate(currentDate, portfolioType, portfolioSubtype, window.currentCurrency);
                    } else {
                        // 没有日期时使用原始数据
                        populateDropdowns(originalDropdownData);
                    }
                    return;
                }

                // 如果选择了账户，加载对应账户的持有人
                try {
                    // 禁用下拉框防止频繁请求
                    holderSelect.disabled = true;

                    const requestBody = { account: selectedAccount };
                    if (portfolioType) {
                        requestBody.portfolioType = portfolioType;
                    }
                    if (portfolioSubtype) {
                        requestBody.portfolioSubtype = portfolioSubtype;
                    }
                    if (window.currentCurrency) {
                        requestBody.currency = window.currentCurrency;
                    }

                    const response = await fetchWithErrorHandling('/api/holders-by-account', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(requestBody)
                    });

                    const data = await parseResponse(response);

                    if (data.success && data.data.holders) {
                        // 更新持有人下拉框
                        holderSelect.innerHTML = '<option value="">全部持有人</option>';
                        data.data.holders.forEach(holder => {
                            const option = document.createElement('option');
                            option.value = holder;
                            option.textContent = holder;
                            holderSelect.appendChild(option);
                        });
                    } else {
                        showNotification('获取持有人列表失败', 'error');
                    }
                } catch (error) {
                    console.error('获取持有人错误:', error);
                    showNotification('获取持有人列表失败，请重试', 'error');
                } finally {
                    holderSelect.disabled = false;
                }
            });

            // 回车键查询
            document.addEventListener('keypress', function (e) {
                if (e.key === 'Enter') {
                    const isDetailPage = document.documentElement.getAttribute('data-dashboard-page') === 'detail';
                    if (isDetailPage && typeof searchDetailData === 'function') {
                        searchDetailData();
                    } else {
                        searchData();
                    }
                }
            });

            // 重置按钮点击事件绑定
            document.getElementById('resetBtn').addEventListener('click', async function () {
                await resetFilters(); // 点击时执行重置逻辑
            });
        }

