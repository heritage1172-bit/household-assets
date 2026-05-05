/** Charts module — Chart.js visualization for investment returns */
// Note: These functions are currently inline in dashboard.html
// Full extraction planned for next iteration

function draw收益Chart(data) {
            const ctx = document.getElementById('收益Chart').getContext('2d');

            // 准备图表数据
            const dates = data.map(item => formatDate(item.date, 'mm-dd'));
            //const 收益s = data.map(item => item.收益);
            const 收益s = data.map(item => {
                const value = parseFloat(item.收益);
                return isNaN(value) ? 0 : value; // 如果转换失败，默认为0
            });

            // 如果图表已存在，先销毁
            if (收益Chart) {
                收益Chart.destroy();
            }

            // 创建新图表
            收益Chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: dates,
                    datasets: [{
                        label: '日收益',
                        data: 收益s,
                        backgroundColor: 'rgba(30, 64, 175, 0.8)',
                        borderColor: 'rgba(30, 64, 175, 1)',
                        borderWidth: 1,
                        tension: 4,
                        fill: false,
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        },
                        tooltip: {
                            mode: 'index',
                            intersect: false,
                            callbacks: {
                                label: function (context) {
                                    // 关键修复：使用 context.raw 获取当前数据值
                                    const value = context.raw;
                                    return `收益: ¥ ${Math.round(value).toLocaleString()}`;
                                }
                            }
                        }
                    },
                    scales: {
                        x: {
                            grid: {
                                display: false
                            }
                        },
                        y: {
                            beginAtZero: true,
                            ticks: {
                                callback: function (value) {
                                    return '¥ ' + Math.round(value).toLocaleString();
                                }
                            }
                        }
                    }
                }
            });
        }

async function load收益Data() {
            try {
                document.getElementById('收益-loading').classList.remove('hidden');
                document.getElementById('收益-error').classList.add('hidden');

                // 计算30天前的日期
                const endDate = new Date();
                const startDate = new Date();
                startDate.setDate(startDate.getDate() - 30);

                const portfolioType = document.getElementById('portfolioTypeFilter').value;
                const requestBody = {
                    start_date: formatDate(startDate.toISOString().split('T')[0]),
                    end_date: formatDate(endDate.toISOString().split('T')[0])
                };
                if (portfolioType) {
                    requestBody.portfolioType = portfolioType;
                }

                const response = await fetchWithErrorHandling('/api/daily-收益', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(requestBody)
                });

                const data = await parseResponse(response);

                if (data.success && data.data) {
                    // 绘制图表
                    draw收益Chart(data.data);
                } else {
                    document.getElementById('收益-error').classList.remove('hidden');
                }
            } catch (error) {
                console.error('加载收益数据错误:', error);
                document.getElementById('收益-error').classList.remove('hidden');
            } finally {
                document.getElementById('收益-loading').classList.add('hidden');
            }
        }

