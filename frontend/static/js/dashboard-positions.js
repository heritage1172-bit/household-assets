// 仓位查询 - 图表实例
let positionCashRatioChart = null;
let positionAccountChart = null;
let positionOverviewLoaded = false;
window.positionCurrency = '人民币';

async function searchPositionOverview() {
    var dateEl = document.getElementById('positionDateFilter');
    var date = dateEl ? dateEl.value : '';

    if (!date) {
        alert('请选择日期');
        return;
    }

    try {
        showPositionLoading();

        var portfolioTypeEl = document.getElementById('positionPortfolioType');
        var portfolioType = portfolioTypeEl ? portfolioTypeEl.value : '';
        var requestBody = { date: date, currency: window.positionCurrency, excludeShortDebt: true, portfolioType: portfolioType };
        const response = await fetchWithErrorHandling('/api/data', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestBody)
        });

        const result = await parseResponse(response);
        if (result.success) {
            const data = result.data || [];
            const stats = result.statistics || {};

            if (data.length === 0) {
                showPositionEmpty();
                return;
            }

            // 同步获取现金余额(截至所选日期，按币种拆分)
            var cashMap = {};       // key: 账户|持有人|币种
            var cashByCurrency = {}; // key: 币种, value: 该币种总现金
            try {
                var cashUrl = '/api/capital-flows/balance?date=' + encodeURIComponent(date);
                var cashResponse = await fetchWithErrorHandling(cashUrl);
                var cashResult = await parseResponse(cashResponse);
                if (cashResult && cashResult.success && cashResult.data) {
                    cashResult.data.forEach(function(item) {
                        var curr = item['币种'] || '未知';
                        var key = item['账户'] + '|' + item['持有人'] + '|' + curr;
                        var amount = Number(item['现金余额']) || 0;
                        cashMap[key] = amount;
                        if (!cashByCurrency[curr]) cashByCurrency[curr] = 0;
                        cashByCurrency[curr] += amount;
                    });
                }
            } catch (e) {
                console.warn('获取现金余额失败，现金按0计算:', e);
            }

            // 短债归属现金：将短债市值加入现金余额
            if (stats.short_debt_by_currency) {
                Object.keys(stats.short_debt_by_currency).forEach(function(curr) {
                    var sdAmount = Number(stats.short_debt_by_currency[curr]) || 0;
                    if (sdAmount > 0) {
                        if (!cashByCurrency[curr]) cashByCurrency[curr] = 0;
                        cashByCurrency[curr] += sdAmount;
                    }
                });
            }

            const byAccount = aggregateByAccount(data);
            const byCombination = aggregateByCombination(data);
            const cashRatioData = buildCashRatioData(byCombination, cashMap);
            const topResult = getTopHoldings(data, 10);

            const concentration = getConcentration(topResult.holdings, stats.total_amount, stats);

            updatePositionStats(cashMap, cashByCurrency, stats, data.length, concentration, window.positionCurrency);

            updateTopHoldingsTable(topResult.holdings, stats.total_amount, topResult.accountTotals, window.positionCurrency, stats.currency_stats);

            // 先显示容器，再用 requestAnimationFrame 延迟绘制图表，
            // 确保浏览器完成布局后 Chart.js 能获取正确的画布尺寸
            hidePositionLoading();
            requestAnimationFrame(function() {
                drawPositionCharts(cashRatioData, byAccount, window.positionCurrency);
                renderCombinationCards(byCombination, window.positionCurrency);
            });
        } else {
            showPositionError(result.message || '获取数据失败');
        }
    } catch (error) {
        console.error('仓位查询错误:', error);
        showPositionError('网络错误，请检查连接');
    }
}

function buildCashRatioData(combinations, cashMap) {
    var isLocal = window.positionCurrency === '本币';

    if (isLocal) {
        // 本币模式：按(账户,持有人,币种)独立显示，现金从后端获取的按币种数据中精准匹配
        return combinations.map(function(combo) {
            var cashKey = combo.account + '|' + combo.holder + '|' + combo.currency;
            var cash = cashMap[cashKey] || 0;
            var positionTotal = combo.total;
            var totalAssets = positionTotal + cash;
            var label = combo.account + ' / ' + combo.holder + ' [' + combo.currency + ']';

            if (totalAssets <= 0) {
                return {
                    account: combo.account,
                    holder: combo.holder,
                    currency: combo.currency,
                    label: label,
                    positionTotal: positionTotal,
                    cashBalance: cash,
                    totalAssets: 0,
                    positionPct: 100,
                    cashPct: 0,
                    displayCashPct: 0
                };
            }

            if (cash >= 0) {
                return {
                    account: combo.account,
                    holder: combo.holder,
                    currency: combo.currency,
                    label: label,
                    positionTotal: positionTotal,
                    cashBalance: cash,
                    totalAssets: totalAssets,
                    positionPct: positionTotal / totalAssets * 100,
                    cashPct: cash / totalAssets * 100,
                    displayCashPct: cash / totalAssets * 100
                };
            }

            return {
                account: combo.account,
                holder: combo.holder,
                currency: combo.currency,
                label: label,
                positionTotal: positionTotal,
                cashBalance: cash,
                totalAssets: totalAssets,
                positionPct: positionTotal / totalAssets * 100,
                cashPct: cash / totalAssets * 100,
                displayCashPct: 0
            };
        });
    }

    // 人民币模式：汇总各币种现金到账户级别
    var accountCashTotal = {};
    Object.keys(cashMap).forEach(function(key) {
        // key: 账户|持有人|币种
        var parts = key.split('|');
        var acctKey = parts[0] + '|' + parts[1];
        if (!accountCashTotal[acctKey]) accountCashTotal[acctKey] = 0;
        accountCashTotal[acctKey] += cashMap[key];
    });

    return combinations.map(function(combo) {
        var key = combo.account + '|' + combo.holder;
        var cash = accountCashTotal[key] || 0;
        var positionTotal = combo.total;
        var totalAssets = positionTotal + cash;

        if (totalAssets <= 0) {
            return {
                account: combo.account,
                holder: combo.holder,
                positionTotal: positionTotal,
                cashBalance: cash,
                totalAssets: 0,
                positionPct: 100,
                cashPct: 0,
                displayCashPct: 0
            };
        }

        if (cash >= 0) {
            return {
                account: combo.account,
                holder: combo.holder,
                positionTotal: positionTotal,
                cashBalance: cash,
                totalAssets: totalAssets,
                positionPct: positionTotal / totalAssets * 100,
                cashPct: cash / totalAssets * 100,
                displayCashPct: cash / totalAssets * 100
            };
        }

        // 现金为负（杠杆/净取出），持仓占比超100%，堆叠条仅显示正数部分
        var positiveTotal = positionTotal;  // 分母仅用持仓市值
        return {
            account: combo.account,
            holder: combo.holder,
            positionTotal: positionTotal,
            cashBalance: cash,
            totalAssets: totalAssets,
            positionPct: positionTotal / totalAssets * 100,
            cashPct: cash / totalAssets * 100,
            displayCashPct: 0
        };
    });
}

function aggregateByAccount(data) {
    const map = {};
    let total = 0;
    const currencyTotals = {};  // 本币模式：按币种分别计算分母

    data.forEach(item => {
        const account = item['账户'] || '未知';
        const holder = item['持有人'] || '未知';
        const curr = item['币种'] || '未知';
        const isLocal = window.positionCurrency === '本币';
        // 本币模式：key 包含币种，确保不同币种的同一账户独立计算
        const key = account + '|' + holder + (isLocal ? '|' + curr : '');
        const amount = Number(item['计算金额']) || 0;

        if (!map[key]) {
            map[key] = { name: account + ' / ' + holder, currency: curr, amount: 0 };
        }
        map[key].amount += amount;
        total += amount;

        if (isLocal) {
            if (!currencyTotals[curr]) currencyTotals[curr] = 0;
            currencyTotals[curr] += amount;
        }
    });

    const isLocal = window.positionCurrency === '本币';

    return Object.values(map)
        .sort((a, b) => b.amount - a.amount)
        .map(item => ({
            ...item,
            // 本币模式：百分比在同一币种内计算（各币种独立 100%）
            percentage: isLocal
                ? (currencyTotals[item.currency] > 0 ? (item.amount / currencyTotals[item.currency] * 100) : 0)
                : (total > 0 ? (item.amount / total * 100) : 0),
            name: isLocal ? item.name + ' [' + item.currency + ']' : item.name
        }));
}

function aggregateByCombination(data) {
    const comboMap = {};
    const isLocal = window.positionCurrency === '本币';

    data.forEach(item => {
        const account = item['账户'] || '未知';
        const holder = item['持有人'] || '未知';
        const curr = item['币种'] || '未知';
        // 本币模式：key 包含币种，同一账户的不同币种独立成组
        const key = account + '|' + holder + (isLocal ? '|' + curr : '');
        const name = item['名称'] || '未知';
        const type = item['投资类型'] || '';
        const amount = Number(item['计算金额']) || 0;

        if (!comboMap[key]) {
            comboMap[key] = { account: account, holder: holder, currency: curr, total: 0, holdings: {} };
        }
        comboMap[key].total += amount;

        if (!comboMap[key].holdings[name]) {
            comboMap[key].holdings[name] = { name: name, type: type, amount: 0 };
        }
        comboMap[key].holdings[name].amount += amount;
    });

    return Object.values(comboMap)
        .sort((a, b) => b.total - a.total)
        .map(combo => {
            const holdingsList = Object.values(combo.holdings)
                .sort((a, b) => b.amount - a.amount)
                .map(h => ({
                    ...h,
                    percentage: combo.total > 0 ? (h.amount / combo.total * 100) : 0
                }));
            return {
                account: combo.account,
                holder: combo.holder,
                currency: combo.currency,
                total: combo.total,
                holdings: holdingsList
            };
        });
}

function renderCombinationCards(combinations, currency) {
    var container = document.getElementById('positionCombinationCards');
    container.innerHTML = '';

    var isLocal = currency === '本币';
    var colors = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316', '#84cc16', '#ec4899', '#6b7280'];

    // 本币模式：按币种分组
    if (isLocal) {
        var currencyGroups = {};
        combinations.forEach(function(combo) {
            var curr = combo.currency || '未知';
            if (!currencyGroups[curr]) currencyGroups[curr] = [];
            currencyGroups[curr].push(combo);
        });

        var currencyOrder = ['人民币', '美元', '港币', '港元'];
        var remainingCurrencies = Object.keys(currencyGroups).filter(function(c) { return currencyOrder.indexOf(c) === -1; });
        var allCurrencies = currencyOrder.concat(remainingCurrencies.sort(function(a, b) { return a.localeCompare(b, 'zh-CN'); }));

        allCurrencies.forEach(function(curr) {
            var combos = currencyGroups[curr];
            if (!combos || combos.length === 0) return;

            // 添加币种分组标题
            var header = document.createElement('div');
            header.className = 'col-span-full';
            header.innerHTML = '<h4 class="text-sm font-bold text-gray-500 uppercase tracking-wider mt-4 mb-2 first:mt-0">' + curr + '</h4>';
            container.appendChild(header);

            var currencySymbols = { '人民币': '¥', '美元': '$', '港币': 'HK$', '港元': 'HK$' };
            var symbol = currencySymbols[curr] || '';

            combos.forEach(function(combo) {
                var top5 = combo.holdings.slice(0, 5);
                var card = document.createElement('div');
                card.className = 'bg-white rounded-xl shadow-lg p-5';

                var rowsHtml = top5.map(function(h, i) {
                    var barWidth = Math.max(h.percentage, 2);
                    return '<div class="flex items-center gap-2 mb-1.5">' +
                        '<span class="text-xs text-gray-700 w-20 truncate flex-shrink-0" title="' + h.name + '">' + h.name + '</span>' +
                        '<span class="text-xs text-gray-500 flex-shrink-0 w-8 text-right">' + h.percentage.toFixed(1) + '%</span>' +
                        '<div class="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden">' +
                        '<div class="h-full rounded-full" style="width:' + barWidth + '%; background:' + colors[i] + '"></div>' +
                        '</div>' +
                        '</div>';
                }).join('');

                var othersCount = combo.holdings.length - top5.length;
                var othersHtml = othersCount > 0
                    ? '<div class="text-xs text-gray-500 mt-1">+ 其他 ' + othersCount + ' 个标的</div>'
                    : '';

                card.innerHTML =
                    '<div class="flex items-center justify-between mb-3">' +
                    '<div>' +
                    '<h4 class="text-sm font-semibold text-gray-800">' + combo.account + ' / ' + combo.holder + '</h4>' +
                    '<p class="text-xs text-gray-500 mt-0.5">共 ' + combo.holdings.length + ' 个标的</p>' +
                    '</div>' +
                    '<div class="text-right">' +
                    '<p class="text-lg font-bold text-gray-800">' + symbol + formatNumber(combo.total, 0) + '</p>' +
                    '</div>' +
                    '</div>' +
                    '<div class="border-t pt-3">' +
                    rowsHtml +
                    othersHtml +
                    '</div>';

                container.appendChild(card);
            });
        });
    } else {
        // 人民币模式：原有逻辑
        var currencySymbol = '¥';

        combinations.forEach(function(combo) {
            var top5 = combo.holdings.slice(0, 5);
            var card = document.createElement('div');
            card.className = 'bg-white rounded-xl shadow-lg p-5';

            var rowsHtml = top5.map(function(h, i) {
                var barWidth = Math.max(h.percentage, 2);
                return '<div class="flex items-center gap-2 mb-1.5">' +
                    '<span class="text-xs text-gray-700 w-20 truncate flex-shrink-0" title="' + h.name + '">' + h.name + '</span>' +
                    '<span class="text-xs text-gray-500 flex-shrink-0 w-8 text-right">' + h.percentage.toFixed(1) + '%</span>' +
                    '<div class="flex-1 h-2 bg-gray-100 rounded-full overflow-hidden">' +
                    '<div class="h-full rounded-full" style="width:' + barWidth + '%; background:' + colors[i] + '"></div>' +
                    '</div>' +
                    '</div>';
            }).join('');

            var othersCount = combo.holdings.length - top5.length;
            var othersHtml = othersCount > 0
                ? '<div class="text-xs text-gray-500 mt-1">+ 其他 ' + othersCount + ' 个标的</div>'
                : '';

            card.innerHTML =
                '<div class="flex items-center justify-between mb-3">' +
                '<div>' +
                '<h4 class="text-sm font-semibold text-gray-800">' + combo.account + ' / ' + combo.holder + '</h4>' +
                '<p class="text-xs text-gray-500 mt-0.5">共 ' + combo.holdings.length + ' 个标的</p>' +
                '</div>' +
                '<div class="text-right">' +
                '<p class="text-lg font-bold text-gray-800">' + currencySymbol + formatNumber(combo.total, 0) + '</p>' +
                '</div>' +
                '</div>' +
                '<div class="border-t pt-3">' +
                rowsHtml +
                othersHtml +
                '</div>';

            container.appendChild(card);
        });
    }

    document.getElementById('positionCombinationSection').classList.remove('hidden');
}

function getTopHoldings(data, n) {
    n = n || 10;
    var holdingMap = {};
    var accountMap = {};

    // 先计算各账户总金额
    data.forEach(function(item) {
        var account = item['账户'] || '未知';
        var amount = Number(item['计算金额']) || 0;
        if (!accountMap[account]) accountMap[account] = 0;
        accountMap[account] += amount;
    });

    var isLocal = window.positionCurrency === '本币';

    // 按名称聚合
    data.forEach(function(item) {
        var name = item['名称'] || '未知';
        var type = item['投资类型'] || '';
        var account = item['账户'] || '未知';
        var curr = item['币种'] || '未知';
        var amount = Number(item['计算金额']) || 0;
        var dailyProfit = Number(item['日收益']) || 0;

        // 本币模式：key 包含币种，同一标的不同币种独立排名；人民币模式：按名称合并
        var key = name + (isLocal ? '|' + curr : '');

        if (!holdingMap[key]) {
            holdingMap[key] = { name: name, currency: curr, type: type, amount: 0, dailyProfit: 0, primaryAccount: account, primaryAmount: 0, accountMap: {} };
        }
        holdingMap[key].amount += amount;
        holdingMap[key].dailyProfit += dailyProfit;

        // 追踪各账户金额
        if (!holdingMap[key].accountMap[account]) holdingMap[key].accountMap[account] = 0;
        holdingMap[key].accountMap[account] += amount;

        // 更新主账户
        if (holdingMap[key].accountMap[account] > holdingMap[key].primaryAmount) {
            holdingMap[key].primaryAccount = account;
            holdingMap[key].primaryAmount = holdingMap[key].accountMap[account];
        }
    });

    if (isLocal) {
        // 本币模式：按币种分组，各自取 Top N
        var currencyGroups = {};
        Object.values(holdingMap).forEach(function(h) {
            var curr = h.currency || '未知';
            if (!currencyGroups[curr]) currencyGroups[curr] = [];
            currencyGroups[curr].push(h);
        });

        var allTop = [];
        var currencyOrder = ['人民币', '美元', '港币', '港元'];
        var remainingCurrencies = Object.keys(currencyGroups).filter(function(c) { return currencyOrder.indexOf(c) === -1; });
        var allCurrencies = currencyOrder.concat(remainingCurrencies.sort(function(a, b) { return a.localeCompare(b, 'zh-CN'); }));

        allCurrencies.forEach(function(curr) {
            var currHoldings = currencyGroups[curr] || [];
            currHoldings.sort(function(a, b) { return b.amount - a.amount; });
            allTop = allTop.concat(currHoldings.slice(0, n));
        });

        return {
            holdings: allTop,
            accountTotals: accountMap
        };
    }

    // 人民币模式：全局 Top N
    return {
        holdings: Object.values(holdingMap).sort(function(a, b) { return b.amount - a.amount; }).slice(0, n),
        accountTotals: accountMap
    };
}

function getConcentration(topHoldings, totalAmount, stats) {
    if (!topHoldings || topHoldings.length === 0) return { top10: 0, top3: 0, byCurrency: {} };

    var isLocal = window.positionCurrency === '本币';

    if (isLocal) {
        // 本币模式：按币种分组，各自独立计算集中度
        var currencyGroups = {};
        topHoldings.forEach(function(h) {
            var curr = h.currency || '未知';
            if (!currencyGroups[curr]) currencyGroups[curr] = [];
            currencyGroups[curr].push(h);
        });

        var byCurrency = {};
        for (var curr in currencyGroups) {
            var currData = currencyGroups[curr];
            currData.sort(function(a, b) { return b.amount - a.amount; });
            var currTop3Sum = currData.slice(0, 3).reduce(function(sum, h) { return sum + h.amount; }, 0);
            var currTop10Sum = currData.slice(0, 10).reduce(function(sum, h) { return sum + h.amount; }, 0);

            // 分母 = 该币种总市值（不含现金），与重仓标的 Top 10 一致
            var currTotalAmount = (stats && stats.currency_stats && stats.currency_stats[curr]) ? stats.currency_stats[curr].total_amount : 0;

            byCurrency[curr] = {
                top3: currTotalAmount > 0 ? (currTop3Sum / currTotalAmount * 100) : 0,
                top10: currTotalAmount > 0 ? (currTop10Sum / currTotalAmount * 100) : 0
            };
        }
        return { top3: 0, top10: 0, byCurrency: byCurrency };
    }

    // 人民币模式：topHoldings 已按金额降序排列
    var top10Sum = topHoldings.slice(0, 10).reduce(function(sum, h) { return sum + h.amount; }, 0);
    var top3Sum = topHoldings.slice(0, 3).reduce(function(sum, h) { return sum + h.amount; }, 0);

    // 分母 = 总市值（不含现金）
    return {
        top3: totalAmount > 0 ? (top3Sum / totalAmount * 100) : 0,
        top10: totalAmount > 0 ? (top10Sum / totalAmount * 100) : 0,
        byCurrency: {}
    };
}

function updatePositionStats(cashMap, cashByCurrency, stats, count, concentration, currency) {
    var isLocal = currency === '本币';

    // 计算总现金（含短债：短债市值归属现金）
    var totalCash = 0;
    if (cashMap) {
        Object.values(cashMap).forEach(function(v) { totalCash += (Number(v) || 0); });
    }
    totalCash += (stats.short_debt_total || 0);

    var totalAmount = stats.total_amount || 0;
    var totalAssets = totalAmount + totalCash;
    var positionRatio = totalAssets > 0 ? (totalAmount / totalAssets * 100) : 0;

    // 持仓标的数（与币种无关）
    document.getElementById('positionHoldingCount').textContent = count || 0;

    if (isLocal) {
        // ---- 本币模式 ----
        // 总市值、总资产、总仓位、总现金：本币模式不汇总，隐藏主数字
        document.getElementById('positionTotalAmount').textContent = '';
        document.getElementById('positionTotalAmount').classList.add('hidden');
        document.getElementById('positionTotalAssets').textContent = '';
        document.getElementById('positionTotalAssets').classList.add('hidden');
        document.getElementById('positionPositionRatio').textContent = '';
        document.getElementById('positionPositionRatio').classList.add('hidden');
        document.getElementById('positionTotalCash').textContent = '';
        document.getElementById('positionTotalCash').classList.add('hidden');

        // 按币种明细：总市值
        if (stats.currency_stats) {
            renderPositionCurrencyStats('positionTotalAmount', stats.currency_stats, 'total_amount', false, 'text-warning');
            // 总资产按币种 = 市值 + 现金
            var totalAssetsByCurrency = {};
            Object.keys(stats.currency_stats).forEach(function(curr) {
                var currAmount = stats.currency_stats[curr].total_amount || 0;
                var currCash = (cashByCurrency && cashByCurrency[curr]) ? cashByCurrency[curr] : 0;
                totalAssetsByCurrency[curr] = { total_amount: currAmount + currCash };
            });
            renderPositionCurrencyStats('positionTotalAssets', totalAssetsByCurrency, 'total_amount', false, 'text-success');
        }

        // 按币种明细：总现金（从持仓数据推断账户对应币种）
        if (cashByCurrency && Object.keys(cashByCurrency).length > 0) {
            var cashStats = {};
            Object.keys(cashByCurrency).forEach(function(curr) {
                cashStats[curr] = { cash_amount: cashByCurrency[curr] };
            });
            renderPositionCurrencyStats('positionTotalCash', cashStats, 'cash_amount', false, 'text-secondary');
        }

        // 按币种明细：总仓位 = 各币种市值 / 该币种总资产(市值+现金)
        if (stats.currency_stats) {
            var positionRatioByCurrency = {};
            Object.keys(stats.currency_stats).forEach(function(curr) {
                var currAmount = stats.currency_stats[curr].total_amount || 0;
                var currTotalAssets = totalAssetsByCurrency[curr] ? (totalAssetsByCurrency[curr].total_amount || 0) : currAmount;
                positionRatioByCurrency[curr] = {
                    position_ratio: currTotalAssets > 0 ? (currAmount / currTotalAssets * 100) : 0
                };
            });
            renderPositionCurrencyStats('positionPositionRatio', positionRatioByCurrency, 'position_ratio', true, 'text-danger');
        }

        // 前10大权重：按币种
        document.getElementById('positionTop3').textContent = '';
        document.getElementById('positionTop3').classList.add('hidden');
        if (concentration.byCurrency && Object.keys(concentration.byCurrency).length > 0) {
            renderPositionCurrencyStats('positionTop3', concentration.byCurrency, 'top10', true, 'text-primary');
        }

    } else {
        // ---- 人民币模式 ----
        ['positionTotalAmount','positionTotalAssets','positionTotalCash','positionPositionRatio','positionTop3'].forEach(function(id) {
            var el = document.getElementById(id);
            if (el) el.classList.remove('hidden');
        });

        document.getElementById('positionTotalAmount').textContent = totalAmount ? '¥' + formatNumber(totalAmount, 0) : '¥0';
        document.getElementById('positionTotalAssets').textContent = totalAssets ? '¥' + formatNumber(totalAssets, 0) : '¥0';

        var cashEl2 = document.getElementById('positionTotalCash');
        cashEl2.textContent = totalCash ? '¥' + formatNumber(totalCash, 0) : '¥0';
        cashEl2.className = 'text-xl font-bold text-secondary';

        document.getElementById('positionPositionRatio').textContent = positionRatio.toFixed(1) + '%';
        document.getElementById('positionTop3').textContent = concentration.top10 ? concentration.top10.toFixed(1) + '%' : '-';

        hidePositionCurrencyStats();
    }
}

function renderPositionCurrencyStats(elementId, currencyStats, field, isPercent, colorClass) {
    var container = document.getElementById(elementId + '_by_currency');
    if (!container) return;
    container.innerHTML = '';
    container.classList.remove('hidden');

    var currencySymbols = {
        '人民币': '¥',
        '美元': '$',
        '港币': 'HK$',
        '港元': 'HK$'
    };
    var currencyOrder = ['人民币', '美元', '港币', '港元'];
    var remainingCurrencies = Object.keys(currencyStats).filter(function(c) { return currencyOrder.indexOf(c) === -1; });
    var allCurrencies = currencyOrder.concat(remainingCurrencies.sort(function(a, b) { return a.localeCompare(b, 'zh-CN'); }));

    allCurrencies.forEach(function(currency) {
        var values = currencyStats[currency];
        if (!values) return;
        var val = values[field];
        if (val === undefined || val === null) return;

        var row = document.createElement('div');
        row.className = 'flex items-center justify-between text-sm';

        var label = document.createElement('span');
        label.className = 'text-gray-500';
        label.textContent = currency;

        var valueSpan = document.createElement('span');
        valueSpan.className = 'font-medium ' + (colorClass || 'text-gray-900');
        var symbol = currencySymbols[currency] || '';

        if (isPercent) {
            valueSpan.textContent = val.toFixed(1) + '%';
        } else if (field === 'daily_return_rate') {
            valueSpan.textContent = symbol + val.toFixed(2) + '%';
        } else {
            valueSpan.textContent = symbol + formatNumber(val, 0);
        }

        row.appendChild(label);
        row.appendChild(valueSpan);
        container.appendChild(row);
    });
}

function hidePositionCurrencyStats() {
    ['positionTotalAmount', 'positionTotalAssets', 'positionTotalCash', 'positionPositionRatio', 'positionTop3'].forEach(function(id) {
        var el = document.getElementById(id + '_by_currency');
        if (el) {
            el.innerHTML = '';
            el.classList.add('hidden');
        }
        // 恢复主数字元素显示
        var mainEl = document.getElementById(id);
        if (mainEl) mainEl.classList.remove('hidden');
    });
}

function drawPositionCharts(cashRatioData, accountData, currency) {
    var isLocal = currency === '本币';
    var colors = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316', '#84cc16', '#ec4899', '#6b7280'];

    // 销毁旧图表
    if (positionCashRatioChart) { positionCashRatioChart.destroy(); positionCashRatioChart = null; }
    if (positionAccountChart) { positionAccountChart.destroy(); positionAccountChart = null; }

    // 清理旧动态图表实例
    if (window._positionDynamicCharts) {
        window._positionDynamicCharts.forEach(function(c) { c.destroy(); });
    }
    window._positionDynamicCharts = [];

    if (isLocal) {
        drawPositionChartsLocal(cashRatioData, accountData, colors);
        return;
    }

    // ---- 人民币模式 ----
    var currencySymbol = '¥';

    // 如果从本币模式切换回来，需要恢复图表容器 HTML
    if (!document.getElementById('positionCashRatioChart') || !document.getElementById('positionAccountChart')) {
        var chartsSection = document.getElementById('positionChartsSection');
        chartsSection.classList.add('lg:grid-cols-2');
        chartsSection.classList.remove('lg:grid-cols-1', 'lg:grid-cols-3');
        chartsSection.innerHTML =
            '<div class="bg-white rounded-xl shadow-lg p-6">' +
            '<h3 class="text-base font-semibold text-gray-800 mb-4">账户持仓/现金占比</h3>' +
            '<div class="h-64"><canvas id="positionCashRatioChart"></canvas></div>' +
            '<div id="positionCashRatioLegend" class="mt-4 space-y-1"></div>' +
            '</div>' +
            '<div class="bg-white rounded-xl shadow-lg p-6">' +
            '<h3 class="text-base font-semibold text-gray-800 mb-4">按账户仓位分布</h3>' +
            '<div class="h-64"><canvas id="positionAccountChart"></canvas></div>' +
            '<div id="positionAccountLegend" class="mt-4 space-y-1"></div>' +
            '</div>';
    }

    // 账户持仓/现金占比 横向堆叠条形图
    var labels = cashRatioData.map(function(d) { return d.account + ' / ' + d.holder; });
    var positionPcts = cashRatioData.map(function(d) { return d.positionPct; });
    var cashPcts = cashRatioData.map(function(d) { return d.displayCashPct; });

    var maxPct = Math.max.apply(null, cashRatioData.map(function(d) { return d.positionPct; }));
    var xMax = Math.max(100, Math.ceil(maxPct / 10) * 10 + 10);

    var cashCtx = document.getElementById('positionCashRatioChart').getContext('2d');
    positionCashRatioChart = new Chart(cashCtx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                {
                    label: '持仓占比',
                    data: positionPcts,
                    backgroundColor: '#3b82f6',
                    borderWidth: 0,
                    borderRadius: 4
                },
                {
                    label: '现金占比',
                    data: cashPcts,
                    backgroundColor: '#d1d5db',
                    borderWidth: 0,
                    borderRadius: 4
                }
            ]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    stacked: true,
                    max: xMax,
                    ticks: {
                        callback: function(v) { return v + '%'; }
                    },
                    grid: {
                        display: false
                    }
                },
                y: {
                    stacked: true,
                    grid: {
                        display: false
                    },
                    ticks: {
                        font: { size: 11 }
                    }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function(ctx) {
                            var d = cashRatioData[ctx.dataIndex];
                            if (ctx.datasetIndex === 0) {
                                return ' 持仓: ' + currencySymbol + formatNumber(d.positionTotal, 0) + ' (' + d.positionPct.toFixed(1) + '%)';
                            } else {
                                return ' 现金: ' + currencySymbol + formatNumber(d.cashBalance, 0) + ' (' + d.cashPct.toFixed(1) + '%)';
                            }
                        }
                    }
                }
            }
        }
    });

    var cashLegend = document.getElementById('positionCashRatioLegend');
    cashLegend.innerHTML = cashRatioData.map(function(d, i) {
        var posAmtStr = currencySymbol + formatNumber(d.positionTotal, 0);
        var cashAmtStr = currencySymbol + formatNumber(Math.abs(d.cashBalance), 0);
        var cashColorClass = 'text-amber-600';
        if (d.cashBalance < 0) {
            cashAmtStr = '-' + cashAmtStr;
            cashColorClass = 'text-red-500';
        }
        return '<div class="flex items-center py-1">' +
            '<div class="flex items-center flex-1 min-w-0">' +
            '<span class="w-3 h-3 rounded-full mr-2 flex-shrink-0" style="background:#3b82f6"></span>' +
            '<span class="text-sm text-gray-700 truncate">' + d.account + ' / ' + d.holder + '</span>' +
            '</div>' +
            '<span class="text-sm font-medium text-gray-800 text-right flex-shrink-0" style="width:4rem">' + d.positionPct.toFixed(1) + '%</span>' +
            '<span class="text-sm font-medium text-blue-600 text-right flex-shrink-0" style="width:8.5rem">持仓 ' + posAmtStr + '</span>' +
            '<span class="text-sm text-right flex-shrink-0 ' + cashColorClass + '" style="width:8.5rem">现金 ' + cashAmtStr + '</span>' +
            '</div>';
    }).join('');

    // 按账户饼图
    var accountCtx = document.getElementById('positionAccountChart').getContext('2d');
    positionAccountChart = new Chart(accountCtx, {
        type: 'doughnut',
        data: {
            labels: accountData.map(function(d) { return d.name; }),
            datasets: [{
                data: accountData.map(function(d) { return d.amount; }),
                backgroundColor: colors.slice(0, accountData.length),
                borderWidth: 2,
                borderColor: '#fff'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function(ctx) {
                            var item = accountData[ctx.dataIndex];
                            return ' ' + item.name + ': ' + currencySymbol + formatNumber(item.amount, 0) + ' (' + item.percentage.toFixed(1) + '%)';
                        }
                    }
                }
            }
        }
    });

    var accountLegend = document.getElementById('positionAccountLegend');
    accountLegend.innerHTML = accountData.map(function(d, i) {
        return '<div class="flex items-center py-1">' +
            '<div class="flex items-center flex-1 min-w-0">' +
            '<span class="w-3 h-3 rounded-full mr-2 flex-shrink-0" style="background:' + colors[i] + '"></span>' +
            '<span class="text-sm text-gray-700 truncate">' + d.name + '</span>' +
            '</div>' +
            '<span class="text-sm font-medium text-gray-800 text-right flex-shrink-0" style="width:4rem">' + d.percentage.toFixed(1) + '%</span>' +
            '<span class="text-sm font-medium text-blue-600 text-right flex-shrink-0" style="width:8.5rem">' + currencySymbol + formatNumber(d.amount, 0) + '</span>' +
            '</div>';
    }).join('');

}

/**
 * 本币模式：按币种分别绘制饼图
 */
function drawPositionChartsLocal(cashRatioData, accountData, colors) {
    var chartsContainer = document.getElementById('positionChartsSection');
    // 改为三列并排布局
    chartsContainer.classList.remove('lg:grid-cols-2');
    chartsContainer.classList.add('lg:grid-cols-3');

    // 清空图表区域
    chartsContainer.innerHTML = '';

    // ---- 1. 按币种分别绘制账户仓位饼图（移到上方） ----
    var normalizedAccountData = accountData.map(function(d) {
        var c = d.currency;
        if (c === '港元') c = '港币';
        return { name: d.name.replace(' [港元]', ' [港币]'), currency: c, amount: d.amount, percentage: d.percentage };
    });

    var accountCurrencyGroups = {};
    normalizedAccountData.forEach(function(d) {
        var curr = d.currency || '未知';
        if (!accountCurrencyGroups[curr]) accountCurrencyGroups[curr] = [];
        accountCurrencyGroups[curr].push(d);
    });

    var currencyOrder = ['人民币', '美元', '港币'];
    var remainingCurrencies = Object.keys(accountCurrencyGroups).filter(function(c) { return currencyOrder.indexOf(c) === -1; });
    var allCurrencies = currencyOrder.concat(remainingCurrencies.sort(function(a, b) { return a.localeCompare(b, 'zh-CN'); }));

    var currencySymbols = { '人民币': '¥', '美元': '$', '港币': 'HK$' };

    // 先渲染饼图卡片
    allCurrencies.forEach(function(curr, idx) {
        var currAccountData = accountCurrencyGroups[curr];
        if (!currAccountData || currAccountData.length === 0) return;

        var symbol = currencySymbols[curr] || '';

        var card = document.createElement('div');
        card.className = 'bg-white rounded-xl shadow-lg p-6';
        card.innerHTML =
            '<h3 class="text-base font-semibold text-gray-800 mb-4">' + curr + ' — 账户仓位分布</h3>' +
            '<div class="h-64"><canvas id="positionAccountChart_' + idx + '"></canvas></div>' +
            '<div id="positionAccountLegend_' + idx + '" class="mt-4 space-y-1"></div>';
        chartsContainer.appendChild(card);

        var ctx = document.getElementById('positionAccountChart_' + idx).getContext('2d');
        var chart = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: currAccountData.map(function(d) { return d.name; }),
                datasets: [{
                    data: currAccountData.map(function(d) { return d.amount; }),
                    backgroundColor: colors.slice(0, currAccountData.length),
                    borderWidth: 2,
                    borderColor: '#fff'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: function(ctx) {
                                var item = currAccountData[ctx.dataIndex];
                                return ' ' + item.name.replace(' [' + curr + ']', '') + ': ' + symbol + formatNumber(item.amount, 0) + ' (' + item.percentage.toFixed(1) + '%)';
                            }
                        }
                    }
                }
            }
        });
        window._positionDynamicCharts.push(chart);

        var legend = document.getElementById('positionAccountLegend_' + idx);
        legend.innerHTML = currAccountData.map(function(d, i) {
            return '<div class="flex items-center py-1">' +
                '<div class="flex items-center flex-1 min-w-0">' +
                '<span class="w-3 h-3 rounded-full mr-2 flex-shrink-0" style="background:' + colors[i % colors.length] + '"></span>' +
                '<span class="text-sm text-gray-700 truncate">' + d.name.replace(' [' + curr + ']', '') + '</span>' +
                '</div>' +
                '<span class="text-sm font-medium text-gray-800 text-right flex-shrink-0" style="width:4rem">' + d.percentage.toFixed(1) + '%</span>' +
                '<span class="text-sm font-medium text-blue-600 text-right flex-shrink-0" style="width:8.5rem">' + symbol + formatNumber(d.amount, 0) + '</span>' +
                '</div>';
        }).join('');
    });

    // ---- 2. 账户持仓/现金占比（移到饼图下方） ----
    if (cashRatioData && cashRatioData.length > 0) {
        var normalizedCashRatio = cashRatioData.map(function(d) {
            var c = d.currency;
            if (c === '港元') c = '港币';
            return {
                account: d.account, holder: d.holder, currency: c,
                label: d.label ? d.label.replace('[港元]', '[港币]') : (d.account + ' / ' + d.holder + ' [' + c + ']'),
                positionTotal: d.positionTotal, cashBalance: d.cashBalance,
                totalAssets: d.totalAssets, positionPct: d.positionPct,
                cashPct: d.cashPct, displayCashPct: d.displayCashPct
            };
        });

        var cashCard = document.createElement('div');
        cashCard.className = 'bg-white rounded-xl shadow-lg p-6 col-span-full';
        cashCard.innerHTML = '<h3 class="text-base font-semibold text-gray-800 mb-4">账户持仓/现金占比</h3>';

        // 按账户-持有人分组（合并港币/港元后重新聚合）
        var cashGrouped = {};
        normalizedCashRatio.forEach(function(d) {
            var key = d.account + '|' + d.holder;
            if (!cashGrouped[key]) cashGrouped[key] = { account: d.account, holder: d.holder, currencies: {} };
            // 同一币种合并金额
            var cKey = d.currency;
            if (!cashGrouped[key].currencies[cKey]) {
                cashGrouped[key].currencies[cKey] = {
                    currency: cKey,
                    positionTotal: 0,
                    cashBalance: 0,
                    totalAssets: 0
                };
            }
            cashGrouped[key].currencies[cKey].positionTotal += d.positionTotal;
            cashGrouped[key].currencies[cKey].cashBalance += d.cashBalance;
            cashGrouped[key].currencies[cKey].totalAssets += d.totalAssets;
        });

        // 重新计算百分比并转为数组
        var groups = Object.values(cashGrouped).map(function(g) {
            var currencyList = Object.values(g.currencies).map(function(c) {
                var posTotal = c.positionTotal;
                var cashBal = c.cashBalance;
                var totalAssets = posTotal + cashBal;
                if (totalAssets <= 0) {
                    return { currency: c.currency, positionTotal: posTotal, cashBalance: cashBal,
                        totalAssets: 0, positionPct: 100, cashPct: 0, displayCashPct: 0 };
                }
                if (cashBal >= 0) {
                    return { currency: c.currency, positionTotal: posTotal, cashBalance: cashBal,
                        totalAssets: totalAssets, positionPct: posTotal / totalAssets * 100,
                        cashPct: cashBal / totalAssets * 100, displayCashPct: cashBal / totalAssets * 100 };
                }
                return { currency: c.currency, positionTotal: posTotal, cashBalance: cashBal,
                    totalAssets: totalAssets, positionPct: posTotal / totalAssets * 100,
                    cashPct: cashBal / totalAssets * 100, displayCashPct: 0 };
            });
            return { account: g.account, holder: g.holder, currencies: currencyList };
        }).sort(function(a, b) {
            var aTotal = a.currencies.reduce(function(s, c) { return s + c.positionTotal; }, 0);
            var bTotal = b.currencies.reduce(function(s, c) { return s + c.positionTotal; }, 0);
            return bTotal - aTotal;
        });

        var currOrder = ['人民币', '美元', '港币'];
        var currSymbols = { '人民币': '¥', '美元': '$', '港币': 'HK$' };

        var wrapper = document.createElement('div');
        wrapper.className = 'space-y-4';

        groups.forEach(function(g) {
            g.currencies.sort(function(a, b) {
                var ai = currOrder.indexOf(a.currency); if (ai === -1) ai = 999;
                var bi = currOrder.indexOf(b.currency); if (bi === -1) bi = 999;
                if (ai !== bi) return ai - bi;
                return (a.currency || '').localeCompare(b.currency || '', 'zh-CN');
            });

            var block = document.createElement('div');
            block.className = 'bg-gray-50 rounded-xl p-4';

            // 组标题
            var header = document.createElement('div');
            header.className = 'flex items-center gap-2 mb-3';
            header.innerHTML = '<i class="fa fa-folder-open text-blue-500 text-sm"></i>' +
                '<span class="text-sm font-bold text-gray-800">' + g.account + ' / ' + g.holder + '</span>';
            block.appendChild(header);

            // 表头
            var colHeader = document.createElement('div');
            colHeader.className = 'grid grid-cols-12 gap-3 text-xs text-gray-500 font-medium mb-1.5 px-1';
            colHeader.innerHTML =
                '<span class="col-span-2">币种</span>' +
                '<span class="col-span-5">仓位占比</span>' +
                '<span class="col-span-2 text-right">持仓金额</span>' +
                '<span class="col-span-3 text-right">现金余额</span>';
            block.appendChild(colHeader);

            g.currencies.forEach(function(c) {
                var sym = currSymbols[c.currency] || '';
                var posPct = c.positionPct;
                var cashDispPct = c.displayCashPct > 0 ? c.displayCashPct : (c.cashPct > 0 ? c.cashPct : 0);

                var row = document.createElement('div');
                row.className = 'grid grid-cols-12 gap-3 items-center py-2 border-t border-gray-200/80';

                // 币种
                var currLabel = document.createElement('span');
                currLabel.className = 'col-span-2 text-sm text-gray-700 font-medium';
                currLabel.textContent = c.currency || '';

                // 进度条 + 百分比
                var barCol = document.createElement('div');
                barCol.className = 'col-span-5 flex items-center gap-2';
                var barTrack = document.createElement('div');
                barTrack.className = 'flex-1 h-2.5 bg-gray-200 rounded-full overflow-hidden flex';
                var barPos = document.createElement('div');
                barPos.className = 'h-full rounded-full';
                barPos.style.width = Math.max(posPct, 2) + '%';
                barPos.style.backgroundColor = '#3b82f6';
                var barCash = document.createElement('div');
                barCash.className = 'h-full rounded-full';
                barCash.style.width = Math.max(cashDispPct, 0) + '%';
                barCash.style.backgroundColor = '#d1d5db';
                barTrack.appendChild(barPos);
                barTrack.appendChild(barCash);
                var pctLabel = document.createElement('span');
                pctLabel.className = 'text-xs font-semibold text-blue-600 whitespace-nowrap w-11 text-right';
                pctLabel.textContent = posPct.toFixed(1) + '%';
                barCol.appendChild(barTrack);
                barCol.appendChild(pctLabel);

                // 持仓金额
                var posAmt = document.createElement('span');
                posAmt.className = 'col-span-2 text-sm text-right text-blue-600 font-medium';
                posAmt.textContent = sym + formatNumber(c.positionTotal, 0);

                // 现金余额（负值红色，正值琥珀色）
                var cashAmt = document.createElement('span');
                cashAmt.className = 'col-span-3 text-sm text-right font-medium ' + (c.cashBalance < 0 ? 'text-red-500' : 'text-amber-600');
                cashAmt.textContent = sym + formatNumber(c.cashBalance, 0);

                row.appendChild(currLabel);
                row.appendChild(barCol);
                row.appendChild(posAmt);
                row.appendChild(cashAmt);
                block.appendChild(row);
            });

            wrapper.appendChild(block);
        });

        cashCard.appendChild(wrapper);
        chartsContainer.appendChild(cashCard);
    }
}

function updateTopHoldingsTable(holdings, totalAmount, accountTotals, currency, currencyStats) {
    var section = document.getElementById('positionTopHoldingsSection');
    var isLocal = currency === '本币';

    if (isLocal) {
        // ---- 本币模式：每个币种独立区块 ----
        var currencySymbols = { '人民币': '¥', '美元': '$', '港币': 'HK$', '港元': 'HK$' };
        var currencyColors = { '人民币': '#ef4444', '美元': '#3b82f6', '港币': '#10b981', '港元': '#10b981' };
        var defaultColors = ['#f59e0b', '#8b5cf6', '#06b6d4', '#f97316', '#84cc16', '#ec4899', '#6b7280'];
        var colorIdx = 0;

        var currencyGroups = {};
        holdings.forEach(function(h) {
            var curr = h.currency || '未知';
            if (!currencyGroups[curr]) currencyGroups[curr] = [];
            currencyGroups[curr].push(h);
        });

        var currencyOrder = ['人民币', '美元', '港币', '港元'];
        var remainingCurrencies = Object.keys(currencyGroups).filter(function(c) { return currencyOrder.indexOf(c) === -1; });
        var allCurrencies = currencyOrder.concat(remainingCurrencies.sort(function(a, b) { return a.localeCompare(b, 'zh-CN'); }));

        if (!holdings || holdings.length === 0) {
            section.innerHTML =
                '<h3 class="text-base font-semibold text-gray-800 mb-4">重仓标的 Top 10（按币种）</h3>' +
                '<div class="text-center py-6 text-gray-500">暂无数据</div>';
            return;
        }

        var html = '<h3 class="text-base font-semibold text-gray-800 mb-4">重仓标的 Top 10（按币种）</h3>';

        allCurrencies.forEach(function(curr) {
            var currHoldings = currencyGroups[curr];
            if (!currHoldings || currHoldings.length === 0) return;

            var currTotal = currHoldings.reduce(function(sum, h) { return sum + h.amount; }, 0);
            var symbol = currencySymbols[curr] || '';
            var dotColor = currencyColors[curr] || defaultColors[colorIdx % defaultColors.length];
            if (!currencyColors[curr]) colorIdx++;

            // 占该币种总市值（不含现金）
            var currMarketTotal = (currencyStats && currencyStats[curr]) ? (currencyStats[curr].total_amount || 0) : currTotal;
            var currWeight = currMarketTotal > 0 ? (currTotal / currMarketTotal * 100) : 0;

            html += '<div class="mb-6 last:mb-0">' +
                '<h4 class="text-sm font-bold text-gray-700 mb-3 flex items-center">' +
                '<span class="inline-block w-2.5 h-2.5 rounded-full mr-2 flex-shrink-0" style="background:' + dotColor + '"></span>' +
                curr + ' Top 10' +
                '<span class="text-sm font-semibold text-gray-700 ml-2">' + symbol + formatNumber(currTotal, 0) + '</span>' +
                '<span class="text-base font-bold text-blue-600 ml-2">' + currWeight.toFixed(1) + '%</span>' +
                '<span class="text-xs font-normal text-gray-500 ml-2">共 ' + currHoldings.length + ' 个标的</span>' +
                '</h4>' +
                '<div class="table-container border border-gray-100 rounded-lg">' +
                '<table class="w-full">' +
                '<thead class="bg-gray-50">' +
                '<tr>' +
                '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">#</th>' +
                '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">名称</th>' +
                '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">投资类型</th>' +
                '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">市值</th>' +
                '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">占币种仓</th>' +
                '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">占账户</th>' +
                '</tr>' +
                '</thead>' +
                '<tbody>';

            currHoldings.forEach(function(h, i) {
                var currencyPct = currTotal > 0 ? (h.amount / currTotal * 100) : 0;
                var accountTotal = accountTotals ? (accountTotals[h.primaryAccount] || 0) : 0;
                var accountPct = accountTotal > 0 ? (h.primaryAmount / accountTotal * 100) : 0;

                html += '<tr class="hover:bg-gray-50 transition-colors">' +
                    '<td class="px-4 py-3 text-sm text-gray-500">' + (i + 1) + '</td>' +
                    '<td class="px-4 py-3 text-sm font-medium text-gray-800">' + h.name + '</td>' +
                    '<td class="px-4 py-3 text-sm text-gray-700">' + h.type + '</td>' +
                    '<td class="px-4 py-3 text-sm text-gray-800 text-right">' + symbol + formatNumber(h.amount, 0) + '</td>' +
                    '<td class="px-4 py-3 text-sm text-gray-700 text-right">' + currencyPct.toFixed(1) + '%</td>' +
                    '<td class="px-4 py-3 text-sm text-blue-600 text-right">' + accountPct.toFixed(1) + '%</td>' +
                    '</tr>';
            });

            html += '</tbody></table></div></div>';
        });

        section.innerHTML = html;

    } else {
        // ---- 人民币模式：全局 Top 10 单表 ----
        if (!holdings || holdings.length === 0) {
            section.innerHTML =
                '<h3 class="text-base font-semibold text-gray-800 mb-4">重仓标的 Top 10</h3>' +
                '<div class="text-center py-6 text-gray-500">暂无数据</div>';
            return;
        }

        // Top 10 总市值 / 总市值（不含现金）
        var top10Total = holdings.reduce(function(sum, h) { return sum + h.amount; }, 0);
        var top10Weight = totalAmount > 0 ? (top10Total / totalAmount * 100) : 0;

        var html =
            '<h3 class="text-base font-semibold text-gray-800 mb-4 flex items-center">' +
            '重仓标的 Top 10' +
            '<span class="text-base font-bold text-blue-600 ml-2">' + top10Weight.toFixed(1) + '%</span>' +
            '</h3>' +
            '<div class="table-container">' +
            '<table class="w-full">' +
            '<thead class="bg-gray-50">' +
            '<tr>' +
            '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">#</th>' +
            '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">名称</th>' +
            '<th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">投资类型</th>' +
            '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">市值</th>' +
            '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">占总仓</th>' +
            '<th class="px-4 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">占账户</th>' +
            '</tr>' +
            '</thead>' +
            '<tbody>';

        holdings.forEach(function(h, i) {
            var totalPct = totalAmount > 0 ? (h.amount / totalAmount * 100) : 0;
            var accountTotal = accountTotals ? (accountTotals[h.primaryAccount] || 0) : 0;
            var accountPct = accountTotal > 0 ? (h.primaryAmount / accountTotal * 100) : 0;

            html += '<tr class="hover:bg-gray-50 transition-colors">' +
                '<td class="px-4 py-3 text-sm text-gray-500">' + (i + 1) + '</td>' +
                '<td class="px-4 py-3 text-sm font-medium text-gray-800">' + h.name + '</td>' +
                '<td class="px-4 py-3 text-sm text-gray-700">' + h.type + '</td>' +
                '<td class="px-4 py-3 text-sm text-gray-800 text-right">¥' + formatNumber(h.amount, 0) + '</td>' +
                '<td class="px-4 py-3 text-sm text-gray-700 text-right">' + totalPct.toFixed(1) + '%</td>' +
                '<td class="px-4 py-3 text-sm text-blue-600 text-right">' + accountPct.toFixed(1) + '%</td>' +
                '</tr>';
        });

        html += '</tbody></table></div>';
        section.innerHTML = html;
    }
}

async function resetPositionOverview() {
    var latestDate = window.latestAvailableDate || '';
    if (latestDate && positionDatePicker) {
        positionDatePicker.setDate(latestDate, false);
    }

    window.positionCurrency = '人民币';
    updatePositionCurrencyButtonStyle('人民币');
    hidePositionCurrencyStats();

    var portfolioTypeEl = document.getElementById('positionPortfolioType');
    if (portfolioTypeEl) portfolioTypeEl.value = '';

    if (positionCashRatioChart) { positionCashRatioChart.destroy(); positionCashRatioChart = null; }
    if (positionAccountChart) { positionAccountChart.destroy(); positionAccountChart = null; }

    // 清理本币模式的动态图表
    if (window._positionDynamicCharts) {
        window._positionDynamicCharts.forEach(function(c) { c.destroy(); });
        window._positionDynamicCharts = [];
    }

    // 恢复图表区域布局（本币模式可能已改为单列）
    var chartsSection = document.getElementById('positionChartsSection');
    chartsSection.classList.add('lg:grid-cols-2');
    chartsSection.classList.remove('lg:grid-cols-1', 'lg:grid-cols-3');
    // 恢复默认的图表容器内容
    chartsSection.innerHTML =
        '<div class="bg-white rounded-xl shadow-lg p-6">' +
        '<h3 class="text-base font-semibold text-gray-800 mb-4">账户持仓/现金占比</h3>' +
        '<div class="h-64"><canvas id="positionCashRatioChart"></canvas></div>' +
        '<div id="positionCashRatioLegend" class="mt-4 space-y-1"></div>' +
        '</div>' +
        '<div class="bg-white rounded-xl shadow-lg p-6">' +
        '<h3 class="text-base font-semibold text-gray-800 mb-4">按账户仓位分布</h3>' +
        '<div class="h-64"><canvas id="positionAccountChart"></canvas></div>' +
        '<div id="positionAccountLegend" class="mt-4 space-y-1"></div>' +
        '</div>';

    // 恢复 Top 10 区域（updateTopHoldingsTable 会在下次查询时全量重建）
    var topSection = document.getElementById('positionTopHoldingsSection');
    topSection.innerHTML = '<h3 class="text-base font-semibold text-gray-800 mb-4">重仓标的 Top 10</h3>';
    document.getElementById('positionCashRatioLegend').innerHTML = '';
    document.getElementById('positionAccountLegend').innerHTML = '';
    ['positionTotalAmount','positionTotalAssets','positionTotalCash','positionPositionRatio','positionTop3'].forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.classList.remove('hidden');
    });
    document.getElementById('positionTotalAmount').textContent = '¥0';
    document.getElementById('positionHoldingCount').textContent = '0';
    document.getElementById('positionTotalAssets').textContent = '¥0';
    document.getElementById('positionTotalCash').textContent = '¥0';
    document.getElementById('positionPositionRatio').textContent = '-';
    document.getElementById('positionTop3').textContent = '-';
    document.getElementById('positionChartsSection').classList.add('hidden');
    document.getElementById('positionTopHoldingsSection').classList.add('hidden');
    document.getElementById('positionCombinationSection').classList.add('hidden');
    document.getElementById('positionCombinationCards').innerHTML = '';
    document.getElementById('positionEmptyState').classList.add('hidden');
    document.getElementById('positionLoadingState').classList.add('hidden');
    document.getElementById('positionErrorState').classList.add('hidden');
    document.getElementById('positionStatCards').classList.add('hidden');
}

function showPositionLoading() {
    document.getElementById('positionStatCards').classList.add('hidden');
    document.getElementById('positionChartsSection').classList.add('hidden');
    document.getElementById('positionTopHoldingsSection').classList.add('hidden');
    document.getElementById('positionCombinationSection').classList.add('hidden');
    document.getElementById('positionEmptyState').classList.add('hidden');
    document.getElementById('positionErrorState').classList.add('hidden');
    document.getElementById('positionLoadingState').classList.remove('hidden');
}

function hidePositionLoading() {
    document.getElementById('positionLoadingState').classList.add('hidden');
    document.getElementById('positionStatCards').classList.remove('hidden');
    document.getElementById('positionChartsSection').classList.remove('hidden');
    document.getElementById('positionTopHoldingsSection').classList.remove('hidden');
    document.getElementById('positionCombinationSection').classList.remove('hidden');
}

function showPositionError(message) {
    document.getElementById('positionLoadingState').classList.add('hidden');
    document.getElementById('positionErrorState').classList.remove('hidden');
    document.getElementById('positionErrorMsg').textContent = message || '加载失败';
}

function showPositionEmpty() {
    document.getElementById('positionLoadingState').classList.add('hidden');
    document.getElementById('positionEmptyState').classList.remove('hidden');
}

var positionEventsInitialized = false;

function updatePositionCurrencyButtonStyle(currency) {
    var rmbBtn = document.getElementById('positionRmbBtn');
    var localCurrencyBtn = document.getElementById('positionLocalCurrencyBtn');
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

function setupPositionEventListeners() {
    if (positionEventsInitialized) return;
    positionEventsInitialized = true;

    var searchBtn = document.getElementById('positionSearchBtn');
    var resetBtn = document.getElementById('positionResetBtn');
    var retryBtn = document.getElementById('positionRetryBtn');

    if (searchBtn) {
        searchBtn.addEventListener('click', function() { searchPositionOverview(); });
    }
    if (resetBtn) {
        resetBtn.addEventListener('click', function() { resetPositionOverview(); });
    }
    if (retryBtn) {
        retryBtn.addEventListener('click', function() { searchPositionOverview(); });
    }

    var positionRmbBtn = document.getElementById('positionRmbBtn');
    var positionLocalCurrencyBtn = document.getElementById('positionLocalCurrencyBtn');

    if (positionRmbBtn) {
        positionRmbBtn.addEventListener('click', function() {
            if (window.positionCurrency === '人民币') return;
            updatePositionCurrencyButtonStyle('人民币');
            window.positionCurrency = '人民币';
            if (positionOverviewLoaded) {
                searchPositionOverview();
            }
        });
    }
    if (positionLocalCurrencyBtn) {
        positionLocalCurrencyBtn.addEventListener('click', function() {
            if (window.positionCurrency === '本币') return;
            updatePositionCurrencyButtonStyle('本币');
            window.positionCurrency = '本币';
            if (positionOverviewLoaded) {
                searchPositionOverview();
            }
        });
    }

    var portfolioTypeEl = document.getElementById('positionPortfolioType');
    if (portfolioTypeEl) {
        portfolioTypeEl.addEventListener('change', function() {
            if (positionOverviewLoaded) {
                searchPositionOverview();
            }
        });
    }

    updatePositionCurrencyButtonStyle(window.positionCurrency);
}

/**
 * 仓位查询页面独立初始化入口
 * 由 positions.html 内联脚本在 DOMContentLoaded 后调用
 */
function initPositionsPage() {
    window.positionCurrency = '人民币';
    detectApiBaseUrl();

    // 优化：/api/init 已包含 available_dates，无需并行请求 /api/available-dates
    fetchWithErrorHandling('/api/init').then(parseResponse).then(function (initData) {
        if (!initData.success) throw new Error(initData.message || '初始化数据失败');

        var availableDates = initData.data.available_dates || [];
        var latestDate = initData.data.max_date || '';

        // 使用统一的日期选择器（交易日限制模式，预加载日期避免重复请求）
        createDatePicker('#positionDateFilter', {
            restrictToTradeDates: true,
            availableDates: availableDates,
            defaultDate: latestDate,
            onChange: function(dateStr) {
                if (positionOverviewLoaded) {
                    searchPositionOverview();
                }
            }
        });

        // 填充投资类型下拉框
        var portfolioTypes = initData.data.portfolio_types || [];
        var portfolioTypeEl = document.getElementById('positionPortfolioType');
        if (portfolioTypeEl) {
            portfolioTypeEl.innerHTML = '<option value="">全部</option>' +
                portfolioTypes.map(function(t) {
                    return '<option value="' + t + '">' + t + '</option>';
                }).join('');
        }

        setupPositionEventListeners();
        positionOverviewLoaded = true;
        searchPositionOverview();
    }).catch(function (error) {
        console.error('仓位查询初始化错误:', error);
        var errEl = document.getElementById('positionErrorState');
        var errMsg = document.getElementById('positionErrorMsg');
        if (errEl) errEl.classList.remove('hidden');
        if (errMsg) errMsg.textContent = error.message || '网络错误，请检查连接';
    });
}
