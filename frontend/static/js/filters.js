/** Filters module — dropdown population, date picker, filter logic */
// Note: These functions are currently inline in holdings.html
// Full extraction planned for next iteration

function populateDropdowns(data) {
            // 保存原始数据
            originalDropdownData.accounts = [...data.accounts];
            originalDropdownData.holders = [...data.holders];
            originalDropdownData.names = [...data.names];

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
        }

async function getFiltersByDate(date, portfolioType = '') {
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

function setupEventListeners() {
            console.log('设置事件监听器...');

            // 组合类型筛选变化事件
            document.getElementById('portfolioTypeFilter').addEventListener('change', async function () {
                await filterAccountsByPortfolioType();
                // 如果当前在收益页面，重新加载图表数据
                const 收益Page = document.getElementById('investment收益-page');
                if (收益Page && !收益Page.classList.contains('hidden')) {
                    load收益Data();
                }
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
                // 重置其他筛选器的选择
                document.getElementById('accountFilter').value = '';
                document.getElementById('holderFilter').value = '';

                // 只有选择了日期才加载筛选选项（同时考虑投资类型）
                if (selectedDate) {
                    await getFiltersByDate(selectedDate, portfolioType);
                }
            });

            // 新增：账户筛选变化事件
            document.getElementById('accountFilter').addEventListener('change', async function () {
                const selectedAccount = this.value;
                const holderSelect = document.getElementById('holderFilter');

                // 保存当前日期和投资类型用于过滤
                const currentDate = document.getElementById('dateFilter').value;
                const portfolioType = document.getElementById('portfolioTypeFilter').value;

                // 如果未选择账户，恢复该日期下的所有持有人（考虑投资类型）
                if (!selectedAccount) {
                    if (currentDate) {
                        // 调用已有的按日期获取筛选条件接口
                        await getFiltersByDate(currentDate, portfolioType);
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
                    searchData();
                }
            });

            // 收益页面重试按钮
            document.getElementById('收益-retry').addEventListener('click', load收益Data);

            // 重置按钮点击事件绑定
            document.getElementById('resetBtn').addEventListener('click', async function () {
                await resetFilters(); // 点击时执行重置逻辑
            });
        }

async function filterAccountsByPortfolioType() {
            const portfolioType = document.getElementById('portfolioTypeFilter').value;
            const currentDate = document.getElementById('dateFilter').value;

            if (!portfolioType) {
                // 全部类型：恢复原始数据（如果有日期则按日期获取）
                if (currentDate) {
                    await getFiltersByDate(currentDate);
                } else {
                    populateDropdowns(originalDropdownData);
                }
                return;
            }

            // 有投资类型筛选
            if (currentDate) {
                // 按日期+投资类型获取筛选条件
                await getFiltersByDate(currentDate, portfolioType);
            } else {
                // 未选日期时无法精确筛选，保持当前数据
                // 清空账户和持有人选择
                document.getElementById('accountFilter').value = '';
                document.getElementById('holderFilter').value = '';
            }
        }

