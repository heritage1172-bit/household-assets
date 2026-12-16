        // ==================== 脚本管理 ====================
        const SCRIPT_IDS = [
            { id: 'marketCalendar', name: '更新交易日历', apiPrefix: 'market-calendar' },
            { id: 'nav',            name: '更新净值数据', apiPrefix: 'nav' },
            { id: 'exchangeRate',   name: '更新汇率数据', apiPrefix: 'exchange-rate' },
            { id: 'snapshot',       name: '更新交易快照', apiPrefix: 'snapshots' },
        ];

        function formatScriptStatus(status) {
            if (status.status === 'idle') return { line1: '从未运行', line2: '', statusType: 'idle' };
            const time = status.last_run || '';
            if (status.status === 'running') return { line1: '正在更新', line2: '', statusType: 'running' };
            if (status.status === 'success') return { line1: '✓ 更新成功', line2: time, statusType: 'success' };
            if (status.status === 'failed') return { line1: '✗ 更新失败', line2: time, statusType: 'failed' };
            return { line1: '从未运行', line2: '', statusType: 'idle' };
        }

        function capitalize(str) {
            return str.charAt(0).toUpperCase() + str.slice(1);
        }

        function updateScriptUI(scriptId, statusData) {
            const line1El = document.getElementById(scriptId + 'StatusLine1');
            const line2El = document.getElementById(scriptId + 'StatusLine2');
            const btnId = 'sync' + capitalize(scriptId) + 'Btn';
            const btn = document.getElementById(btnId);
            const iconId = 'sync' + capitalize(scriptId) + 'BtnIcon';
            const btnIcon = document.getElementById(iconId);
            const textId = 'sync' + capitalize(scriptId) + 'BtnText';
            const btnText = document.getElementById(textId);
            const toggleId = 'toggle' + capitalize(scriptId) + 'LogBtn';
            const toggleBtn = document.getElementById(toggleId);
            const outputEl = document.getElementById(scriptId + 'Output');

            var fmt = formatScriptStatus(statusData);
            if (line1El) {
                line1El.textContent = fmt.line1;
                line1El.className = 'text-xs truncate';
                if (fmt.statusType === 'success') {
                    line1El.classList.add('text-green-600', 'font-medium');
                } else if (fmt.statusType === 'failed') {
                    line1El.classList.add('text-red-600', 'font-medium');
                } else {
                    line1El.classList.add('text-gray-500');
                }
            }
            if (line2El) {
                if (fmt.line2) {
                    line2El.textContent = fmt.line2;
                    line2El.classList.remove('hidden');
                } else {
                    line2El.textContent = '';
                    line2El.classList.add('hidden');
                }
            }

            // 全量同步运行时，按钮状态由 updateScriptBtnsForSyncAll 统一管理，禁止覆盖
            if (isSyncAllRunning) return;

            if (btn) btn.disabled = (statusData.status === 'running');
            if (btnIcon) btnIcon.className = (statusData.status === 'running') ? 'fa fa-spinner fa-pulse mr-1' : 'fa fa-refresh mr-1';
            if (btnText) btnText.textContent = (statusData.status === 'running') ? '运行中...' : '更新';

            if (toggleBtn) {
                toggleBtn.classList.toggle('hidden', !statusData.output);
            }
            if (outputEl && statusData.output) {
                outputEl.textContent = statusData.output;
            }
        }

        async function startScript(scriptId, apiPrefix) {
            var syncFn, statusFn;
            if (apiPrefix === 'market-calendar') {
                syncFn = syncMarketCalendar;
                statusFn = getMarketCalendarSyncStatus;
            } else if (apiPrefix === 'nav') {
                syncFn = syncNav;
                statusFn = getNavSyncStatus;
            } else if (apiPrefix === 'exchange-rate') {
                syncFn = syncExchangeRate;
                statusFn = getExchangeRateSyncStatus;
            } else if (apiPrefix === 'snapshots') {
                syncFn = syncSnapshots;
                statusFn = getSnapshotSyncStatus;
            }

            const res = await syncFn();
            if (!res.success) {
                if (res.code === 409) { alert(res.message); return; }
                alert(res.message || '启动失败');
                return;
            }

            // 立即显示"正在更新"，避免轮询延迟期间仍显示"从未运行"
            updateScriptUI(scriptId, { status: 'running' });

            // SSE 实时推送 + 轮询兜底
            var sseUrl = '/api/admin/' + apiPrefix + '/sync/stream';
            var eventSource = null;
            var sseActive = false;
            var pollTimer = null;

            function cleanup() {
                if (eventSource) { eventSource.close(); eventSource = null; }
                if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
            }

            function fallbackPoll() {
                if (sseActive) return;
                statusFn().then(function(statusRes) {
                    if (!statusRes.success || !statusRes.data) {
                        if (!sseActive) pollTimer = setTimeout(fallbackPoll, 1000);
                        return;
                    }
                    updateScriptUI(scriptId, statusRes.data);

                    if (statusRes.data.status === 'running') {
                        if (!sseActive) pollTimer = setTimeout(fallbackPoll, 15000);
                    } else if (statusRes.data.status !== 'running') {
                        cleanup();
                    } else {
                        if (!sseActive) pollTimer = setTimeout(fallbackPoll, 1000);
                    }
                });
            }

            try {
                eventSource = new EventSource(sseUrl);

                eventSource.onopen = function() {
                    sseActive = true;
                };

                eventSource.onmessage = function(event) {
                    try {
                        var statusData = JSON.parse(event.data);
                        updateScriptUI(scriptId, statusData);
                        if (statusData.status !== 'running') {
                            cleanup();
                        }
                    } catch (e) { /* ignore malformed SSE data */ }
                };

                eventSource.onerror = function() {
                    if (sseActive) {
                        sseActive = false;
                        if (eventSource) { eventSource.close(); eventSource = null; }
                        fallbackPoll();
                    }
                };

                // 兜底轮询（SSE 正常时会被跳过）
                pollTimer = setTimeout(fallbackPoll, 3000);
            } catch (e) {
                // EventSource 构造失败，纯轮询
                fallbackPoll();
            }
        }

        async function loadAllScriptStatuses() {
            for (var i = 0; i < SCRIPT_IDS.length; i++) {
                var meta = SCRIPT_IDS[i];
                var statusFn;
                if (meta.apiPrefix === 'market-calendar') {
                    statusFn = getMarketCalendarSyncStatus;
                } else if (meta.apiPrefix === 'nav') {
                    statusFn = getNavSyncStatus;
                } else if (meta.apiPrefix === 'exchange-rate') {
                    statusFn = getExchangeRateSyncStatus;
                } else if (meta.apiPrefix === 'snapshots') {
                    statusFn = getSnapshotSyncStatus;
                }
                try {
                    var statusRes = await statusFn();
                    if (statusRes.success && statusRes.data) {
                        updateScriptUI(meta.id, statusRes.data);
                    }
                } catch (e) {
                    console.error(meta.name + ' 状态加载失败:', e);
                }
            }

            // 检查是否有全量同步正在运行，如果有则覆盖按钮状态并恢复轮询
            try {
                var syncAllStatusRes = await getSyncAllScriptsStatus();
                if (syncAllStatusRes.success && syncAllStatusRes.data && syncAllStatusRes.data.status === 'running') {
                    updateScriptBtnsForSyncAll(syncAllStatusRes.data);

                    // 恢复"更新全部"按钮为停止模式
                    var syncAllBtn = document.getElementById('syncAllScriptsBtn');
                    var syncAllBtnText = document.getElementById('syncAllScriptsBtnText');
                    var syncAllBtnIcon = document.getElementById('syncAllScriptsBtnIcon');
                    var syncAllStatusContainer = document.getElementById('syncAllScriptsStatusContainer');
                    var syncAllStatus = document.getElementById('syncAllScriptsStatus');
                    isSyncAllRunning = true;
                    _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    syncAllStatusContainer.classList.remove('hidden');
                    syncAllStatus.textContent = syncAllStatusRes.data.current_script || '执行中...';
                    syncAllStatus.className = 'text-xs text-gray-500';

                    // 重新建立轮询以保持状态更新
                    restartSyncAllPolling();
                }
            } catch (e) {
                console.error('检查全量同步状态失败:', e);
            }
        }

        // ==================== 脚本按钮事件绑定 ====================
        SCRIPT_IDS.forEach(function(meta) {
            var btnId = 'sync' + capitalize(meta.id) + 'Btn';
            var btn = document.getElementById(btnId);
            if (btn) {
                btn.addEventListener('click', function() {
                    startScript(meta.id, meta.apiPrefix);
                });
            }
        });

        // ==================== 脚本按钮状态管理 ====================
        const SCRIPT_ORDER = [
            { id: 'marketCalendar', name: '更新交易日历' },
            { id: 'nav',            name: '更新净值数据' },
            { id: 'exchangeRate',   name: '更新汇率数据' },
            { id: 'snapshot',       name: '更新交易快照' },
        ];

        function getScriptBtnEls(scriptId) {
            return {
                btn: document.getElementById('sync' + capitalize(scriptId) + 'Btn'),
                icon: document.getElementById('sync' + capitalize(scriptId) + 'BtnIcon'),
                text: document.getElementById('sync' + capitalize(scriptId) + 'BtnText'),
            };
        }

        function setScriptBtnState(scriptId, disabled, iconClass, textContent) {
            var els = getScriptBtnEls(scriptId);
            if (els.btn) els.btn.disabled = disabled;
            if (els.icon) els.icon.className = iconClass;
            if (els.text) els.text.textContent = textContent;
        }

        function setAllScriptBtnsDisabled(disabled) {
            SCRIPT_ORDER.forEach(function(meta) {
                var btn = document.getElementById('sync' + capitalize(meta.id) + 'Btn');
                if (btn) btn.disabled = disabled;
            });
        }

        function updateScriptBtnsForSyncAll(syncStatus) {
            if (!syncStatus.progress) return;
            var cur = syncStatus.progress.current || 0;
            var total = syncStatus.progress.total || 4;

            SCRIPT_ORDER.forEach(function(meta, idx) {
                if (idx < cur) {
                    // 已完成
                    setScriptBtnState(meta.id, true, 'fa fa-check mr-1', '已更新');
                } else if (idx === cur) {
                    // 正在运行
                    setScriptBtnState(meta.id, true, 'fa fa-spinner fa-pulse mr-1', '更新中...');
                } else {
                    // 等待中
                    setScriptBtnState(meta.id, true, 'fa fa-hourglass-o mr-1', '等待中...');
                }
            });
        }

        function refreshCompletedScriptStatus(allStatus) {
            var completedScriptId = allStatus.completed_script_id;
            if (!completedScriptId) return;

            var meta = null;
            var statusFn = null;
            if (completedScriptId === 'market_calendar') {
                meta = { id: 'marketCalendar' };
                statusFn = getMarketCalendarSyncStatus;
            } else if (completedScriptId === 'nav') {
                meta = { id: 'nav' };
                statusFn = getNavSyncStatus;
            } else if (completedScriptId === 'exchange_rate') {
                meta = { id: 'exchangeRate' };
                statusFn = getExchangeRateSyncStatus;
            } else if (completedScriptId === 'snapshots') {
                meta = { id: 'snapshot' };
                statusFn = getSnapshotSyncStatus;
            }
            if (!meta || !statusFn) return;

            statusFn().then(function(statusRes) {
                if (statusRes.success && statusRes.data) {
                    updateScriptUI(meta.id, statusRes.data);
                }
            }).catch(function() {});
        }

        // "更新全部" / "停止同步" 切换
        var isSyncAllRunning = false;
        document.getElementById('syncAllScriptsBtn').addEventListener('click', async function() {
            var syncAllBtn = document.getElementById('syncAllScriptsBtn');
            var syncAllBtnText = document.getElementById('syncAllScriptsBtnText');
            var syncAllBtnIcon = document.getElementById('syncAllScriptsBtnIcon');
            var syncAllStatusContainer = document.getElementById('syncAllScriptsStatusContainer');
            var syncAllStatus = document.getElementById('syncAllScriptsStatus');
            var syncAllFailedDetail = document.getElementById('syncAllScriptsFailedDetail');

            // ---- 停止模式：点击取消同步 ----
            if (isSyncAllRunning) {
                syncAllBtn.disabled = true;
                syncAllBtnText.textContent = '正在停止...';
                syncAllBtnIcon.className = 'fa fa-spinner fa-pulse mr-1';
                syncAllBtn.className = syncAllBtn.className.replace(/bg-\w+(?:-\d+)?/g, 'bg-gray-400').replace(/hover:bg-\w+(?:-\d+)?/g, '');
                syncAllStatus.textContent = '正在停止...';

                const cancelRes = await cancelSyncAll();
                if (!cancelRes.success) {
                    // 取消失败（可能已结束），恢复运行中状态继续轮询
                    syncAllBtn.disabled = false;
                    _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    syncAllStatus.textContent = '操作失败，继续运行中';
                }
                // 继续轮询，等待 cancelled 状态
                return;
            }

            // ---- 启动模式：开始全量同步 ----
            syncAllBtn.disabled = true;
            syncAllBtnText.textContent = '启动中...';
            syncAllBtnIcon.className = 'fa fa-spinner fa-pulse mr-1';
            syncAllBtn.className = 'bg-gray-400 text-white px-4 py-1.5 rounded-lg text-sm';
            syncAllFailedDetail.classList.add('hidden');
            syncAllFailedDetail.textContent = '';
            syncAllStatusContainer.classList.remove('hidden');
            syncAllStatus.textContent = '正在启动...';
            setAllScriptBtnsDisabled(true);

            const res = await syncAllScripts();
            if (!res.success) {
                alert(res.message || '启动失败');
                _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                syncAllStatus.textContent = '';
                syncAllStatusContainer.classList.add('hidden');
                setAllScriptBtnsDisabled(false);
                loadAllScriptStatuses();
                return;
            }

            // 切换到停止模式
            isSyncAllRunning = true;
            _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon);

            // SSE 实时推送 + 轮询兜底（首次2秒，之后每15秒，超时15分钟）
            var SYNC_ALL_POLL_TIMEOUT = 15 * 60 * 1000;
            var syncAllStartTime = Date.now();
            var syncAllPollTimer = null;
            var syncAllEventSource = null;
            var syncAllSseActive = false;
            var syncAllLastSseMessageAt = 0;
            var SYNC_ALL_SSE_STALE_MS = 4000;

            function isSyncAllSseFresh() {
                return syncAllSseActive && syncAllLastSseMessageAt && Date.now() - syncAllLastSseMessageAt < SYNC_ALL_SSE_STALE_MS;
            }

            function cleanupSyncAll() {
                if (syncAllEventSource) { syncAllEventSource.close(); syncAllEventSource = null; }
                if (syncAllPollTimer) { clearTimeout(syncAllPollTimer); syncAllPollTimer = null; }
            }

            function handleSyncAllStatus(allStatus) {
                refreshCompletedScriptStatus(allStatus);
                if (allStatus.status === 'running') {
                    _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    syncAllStatus.textContent = allStatus.current_script || '执行中...';
                    updateScriptBtnsForSyncAll(allStatus);
                } else if (allStatus.status === 'cancelled') {
                    isSyncAllRunning = false;
                    syncAllStatus.textContent = '已取消';
                    _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    setAllScriptBtnsDisabled(false);
                    loadAllScriptStatuses();
                } else {
                    isSyncAllRunning = false;
                    var finalMsg = (allStatus.status === 'success') ? '全部完成 ✓' : '部分失败 ✗';
                    syncAllStatus.textContent = finalMsg;
                    syncAllStatus.className = 'text-xs';
                    syncAllStatus.classList.add(allStatus.status === 'success' ? 'text-green-600' : 'text-red-600');
                    _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    setAllScriptBtnsDisabled(false);
                    loadAllScriptStatuses();

                    if (allStatus.status !== 'success') {
                        var checks = [
                            { fn: getMarketCalendarSyncStatus, name: '更新交易日历' },
                            { fn: getNavSyncStatus, name: '更新净值数据' },
                            { fn: getExchangeRateSyncStatus, name: '更新汇率数据' },
                            { fn: getSnapshotSyncStatus, name: '更新交易快照' },
                        ];
                        checks.forEach(function(check) {
                            check.fn().then(function(sr) {
                                if (sr.success && sr.data && sr.data.status === 'failed') {
                                    var current = syncAllFailedDetail.textContent || '';
                                    syncAllFailedDetail.textContent = current
                                        ? current + '、' + check.name
                                        : '失败：' + check.name;
                                    syncAllFailedDetail.classList.remove('hidden');
                                }
                            }).catch(function() {});
                        });
                    }
                }
            }

            async function pollSyncAll() {
                if (!isSyncAllRunning) return;
                if (isSyncAllSseFresh()) {
                    syncAllPollTimer = setTimeout(pollSyncAll, 3000);
                    return;
                }

                if (Date.now() - syncAllStartTime >= SYNC_ALL_POLL_TIMEOUT) {
                    isSyncAllRunning = false;
                    syncAllStatus.textContent = '更新超时，请检查后台任务状态';
                    _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                    setAllScriptBtnsDisabled(false);
                    loadAllScriptStatuses();
                    cleanupSyncAll();
                    return;
                }

                const statusRes = await getSyncAllScriptsStatus();
                if (!statusRes.success || !statusRes.data) {
                    syncAllPollTimer = setTimeout(pollSyncAll, 15000);
                    return;
                }

                handleSyncAllStatus(statusRes.data);

                if (isSyncAllRunning) {
                    syncAllPollTimer = setTimeout(pollSyncAll, 15000);
                }
            }

            // 尝试 SSE 连接
            try {
                syncAllEventSource = new EventSource('/api/admin/sync-all/stream');

                syncAllEventSource.onopen = function() {
                    syncAllSseActive = true;
                };

                syncAllEventSource.onmessage = function(event) {
                    try {
                        syncAllLastSseMessageAt = Date.now();
                        var allStatus = JSON.parse(event.data);
                        handleSyncAllStatus(allStatus);
                        if (allStatus.status !== 'running') {
                            cleanupSyncAll();
                        }
                    } catch (e) { /* ignore */ }
                };

                syncAllEventSource.onerror = function() {
                    if (syncAllSseActive) {
                        syncAllSseActive = false;
                        if (syncAllEventSource) { syncAllEventSource.close(); syncAllEventSource = null; }
                        pollSyncAll();
                    }
                };

                // 兜底轮询（SSE 正常时会被跳过）
                syncAllPollTimer = setTimeout(pollSyncAll, 3000);
            } catch (e) {
                // EventSource 构造失败，纯轮询
                syncAllPollTimer = setTimeout(pollSyncAll, 2000);
            }
        });

        // 辅助：切换到停止模式（红色按钮，可点击停止）
        function _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon) {
            syncAllBtn.disabled = false;
            syncAllBtnText.textContent = '停止同步';
            syncAllBtnIcon.className = 'fa fa-stop-circle mr-1';
            syncAllBtn.className = 'bg-red-500 hover:bg-red-600 text-white px-4 py-1.5 rounded-lg transition-colors text-sm';
        }

        // 辅助：恢复到空闲状态（绿色按钮）
        function _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon) {
            syncAllBtn.disabled = false;
            syncAllBtnText.textContent = '更新全部';
            syncAllBtnIcon.className = 'fa fa-refresh mr-1';
            syncAllBtn.className = 'bg-success text-white px-4 py-1.5 rounded-lg hover:bg-emerald-600 transition-colors text-sm';
        }

        // 页面刷新后恢复全量同步的轮询更新
        function restartSyncAllPolling() {
            var SYNC_ALL_POLL_TIMEOUT = 15 * 60 * 1000;
            var startTime = Date.now();

            function poll() {
                if (!isSyncAllRunning) return;

                if (Date.now() - startTime >= SYNC_ALL_POLL_TIMEOUT) {
                    isSyncAllRunning = false;
                    document.getElementById('syncAllScriptsStatus').textContent = '更新超时，请检查后台任务状态';
                    _resetSyncAllBtnToIdle(
                        document.getElementById('syncAllScriptsBtn'),
                        document.getElementById('syncAllScriptsBtnText'),
                        document.getElementById('syncAllScriptsBtnIcon')
                    );
                    setAllScriptBtnsDisabled(false);
                    loadAllScriptStatuses();
                    return;
                }

                getSyncAllScriptsStatus().then(function(statusRes) {
                    if (!statusRes.success || !statusRes.data) {
                        setTimeout(poll, 15000);
                        return;
                    }

                    var allStatus = statusRes.data;
                    refreshCompletedScriptStatus(allStatus);
                    var syncAllBtn = document.getElementById('syncAllScriptsBtn');
                    var syncAllBtnText = document.getElementById('syncAllScriptsBtnText');
                    var syncAllBtnIcon = document.getElementById('syncAllScriptsBtnIcon');
                    var syncAllStatus = document.getElementById('syncAllScriptsStatus');
                    var syncAllFailedDetail = document.getElementById('syncAllScriptsFailedDetail');

                    if (allStatus.status === 'running') {
                        _setSyncAllBtnToStopMode(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                        syncAllStatus.textContent = allStatus.current_script || '执行中...';
                        updateScriptBtnsForSyncAll(allStatus);
                        setTimeout(poll, 15000);
                    } else if (allStatus.status === 'cancelled') {
                        isSyncAllRunning = false;
                        syncAllStatus.textContent = '已取消';
                        _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                        setAllScriptBtnsDisabled(false);
                        loadAllScriptStatuses();
                    } else {
                        isSyncAllRunning = false;
                        var finalMsg = (allStatus.status === 'success') ? '全部完成 ✓' : '部分失败 ✗';
                        syncAllStatus.textContent = finalMsg;
                        syncAllStatus.className = 'text-xs';
                        syncAllStatus.classList.add(allStatus.status === 'success' ? 'text-green-600' : 'text-red-600');
                        _resetSyncAllBtnToIdle(syncAllBtn, syncAllBtnText, syncAllBtnIcon);
                        setAllScriptBtnsDisabled(false);
                        loadAllScriptStatuses();

                        if (allStatus.status !== 'success') {
                            var checks = [
                                { fn: getMarketCalendarSyncStatus, name: '更新交易日历' },
                                { fn: getNavSyncStatus, name: '更新净值数据' },
                                { fn: getExchangeRateSyncStatus, name: '更新汇率数据' },
                                { fn: getSnapshotSyncStatus, name: '更新交易快照' },
                            ];
                            checks.forEach(function(check) {
                                check.fn().then(function(sr) {
                                    if (sr.success && sr.data && sr.data.status === 'failed') {
                                        var current = syncAllFailedDetail.textContent || '';
                                        syncAllFailedDetail.textContent = current
                                            ? current + '、' + check.name
                                            : '失败：' + check.name;
                                        syncAllFailedDetail.classList.remove('hidden');
                                    }
                                }).catch(function() {});
                            });
                        }
                    }
                }).catch(function() {
                    setTimeout(poll, 15000);
                });
            }

            setTimeout(poll, 2000);
        }

        // 日志展开/折叠
        document.querySelectorAll('[id^="toggle"][id$="LogBtn"]').forEach(function(btn) {
            btn.addEventListener('click', function() {
                var outputId = btn.id.replace('toggle', '').replace('LogBtn', 'Output');
                var outputEl = document.getElementById(outputId);
                if (outputEl) {
                    outputEl.classList.toggle('hidden');
                    var icon = btn.querySelector('i');
                    if (icon) {
                        icon.classList.toggle('fa-chevron-down');
                        icon.classList.toggle('fa-chevron-up');
                    }
                }
            });
        });

