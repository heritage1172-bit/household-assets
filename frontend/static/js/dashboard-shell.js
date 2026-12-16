/**
 * dashboard-shell.js — 为 dashboard 系列页面注入共享 UI 壳
 *
 * 注入内容：
 *   1. 顶部导航栏（功能链接 + 当前页高亮 + 用户信息 + 退出按钮）
 *   2. 修改自己密码 Modal
 *   3. AI 智能问答（浮动按钮 + 对话框）
 *
 * 入口：injectDashboardShell({ activePage })
 *   activePage: 'holdings' | 'positions' | 'transactions'
 *
 * 必须在 auth.js 和 api.js 之后加载（依赖 isAdmin, getUsername, logout, getUserRole, changeSelfPassword）
 */

(function () {
    'use strict';

    const NAV_HTML = `
<div id="mainContent">
    <nav class="gradient-bg shadow-lg sticky top-0 z-50">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex justify-between items-center h-16">
                <div class="flex items-center space-x-4">
                    <div class="text-white">
                        <i class="fa fa-line-chart text-2xl"></i>
                    </div>
                    <h1 class="text-xl font-bold text-white">数据分析</h1>
                </div>
                <div class="flex items-center space-x-4">
                    <div class="flex space-x-1 md:space-x-3">
                        <a href="/holdings.html" class="nav-link" data-shell-page="holdings">
                            <i class="fa fa-list-alt mr-1"></i>收益查询
                        </a>
                        <a href="/positions.html" class="nav-link" data-shell-page="positions">
                            <i class="fa fa-pie-chart mr-1"></i>仓位查询
                        </a>
                        <a href="/transactions.html" class="nav-link" data-shell-page="transactions">
                            <i class="fa fa-search mr-1"></i>明细查询
                        </a>
                        <a href="/analytics.html" class="nav-link">
                            <i class="fa fa-file-text mr-1"></i>统计分析
                        </a>
                        <a href="/admin.html" class="nav-link" id="adminNavLink" style="display:none;">
                            <i class="fa fa-cog mr-1"></i>后台管理
                        </a>
                    </div>
                    <div id="userInfo" class="text-white text-sm hidden">
                        <i class="fa fa-user mr-1"></i><a href="#" id="usernameDisplay" class="text-white hover:bg-white/20 px-3 py-1.5 rounded-lg transition-colors duration-200 cursor-pointer inline-block"></a>
                    </div>
                    <button id="logoutBtn" class="bg-gray-500 text-white px-4 py-2 rounded-lg hover:bg-gray-600 transition-colors duration-200">
                        <i class="fa fa-sign-out mr-2"></i>退出登录
                    </button>
                </div>
            </div>
        </div>
    </nav>
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8" id="shellContentSlot"></div>
</div>`;

    const PASSWORD_MODAL_HTML = `
<div id="selfPasswordModal" class="fixed inset-0 z-50 hidden">
    <div class="modal-backdrop absolute inset-0 bg-black/50"></div>
    <div class="absolute inset-0 flex items-center justify-center p-4">
        <div class="bg-white rounded-2xl shadow-xl w-full max-w-md p-6 relative">
            <h3 class="text-xl font-bold text-gray-800 mb-4">修改密码</h3>
            <form id="selfPasswordForm" class="space-y-4">
                <div>
                    <label class="block text-sm font-medium text-gray-700">新密码</label>
                    <div class="relative">
                        <input type="password" id="selfNewPassword" minlength="8" required class="w-full px-3 py-2 pr-10 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent">
                        <button type="button" class="toggle-password absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600" data-target="selfNewPassword">
                            <i class="fa fa-eye"></i>
                        </button>
                    </div>
                    <p class="text-xs text-gray-500 mt-1">密码长度至少为8位</p>
                </div>
                <div id="selfPasswordFormError" class="hidden bg-red-50 border border-red-200 text-red-600 px-3 py-2 rounded-lg text-sm"></div>
                <div class="flex justify-end space-x-3 pt-2">
                    <button type="button" id="cancelSelfPasswordBtn" class="px-4 py-2 border border-gray-300 rounded-lg hover:bg-gray-50">取消</button>
                    <button type="submit" id="saveSelfPasswordBtn" class="px-4 py-2 bg-primary text-white rounded-lg hover:bg-blue-700">保存</button>
                </div>
            </form>
        </div>
    </div>
</div>`;

    const AI_CHAT_HTML = `
<button id="aiChatFab" title="AI 智能问答"
    class="hidden fixed bottom-6 right-6 z-40 w-14 h-14 bg-primary text-white rounded-full shadow-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-400 flex items-center justify-center text-2xl">
    <i class="fa fa-commenting"></i>
</button>
<div id="aiChatDialog" class="hidden-dialog fixed bottom-24 right-6 z-50 w-full max-w-md bg-white rounded-2xl shadow-2xl border border-gray-200 flex flex-col" style="max-height: 560px;">
    <div class="flex items-center justify-between px-5 py-3 border-b border-gray-100 bg-gradient-to-r from-blue-600 to-indigo-600 rounded-t-2xl">
        <div class="flex items-center space-x-2">
            <i class="fa fa-magic text-white"></i>
            <span class="text-white font-semibold">AI 智能问答</span>
        </div>
        <div class="flex items-center space-x-1">
            <button id="aiChatClearBtn" title="清空对话" class="text-white/70 hover:text-white w-7 h-7 flex items-center justify-center rounded">
                <i class="fa fa-refresh text-sm"></i>
            </button>
            <button id="aiChatCloseBtn" title="关闭" class="text-white/70 hover:text-white w-7 h-7 flex items-center justify-center rounded">
                <i class="fa fa-times"></i>
            </button>
        </div>
    </div>
    <div id="aiChatMessages" class="flex-1 overflow-y-auto px-4 py-3 space-y-3" style="min-height: 200px; max-height: 340px;">
        <div class="flex justify-start">
            <div class="bg-gray-100 text-gray-700 px-4 py-2 rounded-2xl rounded-bl-none max-w-[85%] text-sm">
                你好！我是你的投资数据助手。试着问我：
                <ul class="mt-1 ml-3 list-disc text-xs text-gray-500 space-y-0.5">
                    <li>最赚钱的股票有哪些？</li>
                    <li>本月收益汇总</li>
                    <li>各账户持仓占比</li>
                    <li>最近买入的交易记录</li>
                </ul>
            </div>
        </div>
    </div>
    <div class="px-4 py-3 border-t border-gray-100">
        <div class="flex space-x-2">
            <input id="aiChatInput" type="text" placeholder="输入你的问题，如：查询最赚钱的股票"
                class="flex-1 px-4 py-2 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-400 focus:border-transparent text-sm"
                maxlength="500">
            <button id="aiChatSendBtn"
                class="px-4 py-2 bg-primary text-white rounded-xl hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-400 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium">
                发送
            </button>
        </div>
        <p class="text-xs text-gray-400 mt-1 ml-1">按 Enter 发送，AI 生成内容仅供参考</p>
    </div>
</div>`;

    /**
     * 注入共享壳到当前页面
     * @param {Object} config
     * @param {'holdings'|'positions'|'detail'} config.activePage
     */
    window.injectDashboardShell = function (config) {
        config = config || {};
        const activePage = config.activePage || 'holdings';

        // 注入导航栏 + 内容槽位
        document.body.insertAdjacentHTML('afterBegin', NAV_HTML);

        // 高亮当前页导航链接
        const activeLink = document.querySelector('[data-shell-page="' + activePage + '"]');
        if (activeLink) {
            activeLink.classList.add('active');
        }

        // 将页面原有的 <main> 内容移入 shellContentSlot
        const pageMain = document.querySelector('body > main');
        const slot = document.getElementById('shellContentSlot');
        if (pageMain && slot) {
            slot.appendChild(pageMain);
        }

        // 注入密码 Modal 和 AI 对话框（到 body 末尾）
        document.body.insertAdjacentHTML('beforeEnd', PASSWORD_MODAL_HTML);
        document.body.insertAdjacentHTML('beforeEnd', AI_CHAT_HTML);

        // ---------- 绑定共享事件 ----------
        bindShellEvents();
    };

    function bindShellEvents() {
        // 管理员导航链接
        if (typeof isAdmin === 'function' && isAdmin()) {
            const adminLink = document.getElementById('adminNavLink');
            if (adminLink) adminLink.style.display = '';
        }

        // 用户名显示
        const usernameDisplay = document.getElementById('usernameDisplay');
        if (usernameDisplay && typeof getUsername === 'function') {
            usernameDisplay.textContent = getUsername() || '';
        }
        const userInfo = document.getElementById('userInfo');
        if (userInfo) userInfo.classList.remove('hidden');

        // 退出登录
        const logoutBtn = document.getElementById('logoutBtn');
        if (logoutBtn && typeof logout === 'function') {
            logoutBtn.addEventListener('click', logout);
        }

        bindPasswordModal();
        bindAiChat();
    }

    function bindPasswordModal() {
        // 密码显示/隐藏切换
        document.addEventListener('click', function (e) {
            const toggleBtn = e.target.closest('.toggle-password');
            if (!toggleBtn) return;
            const input = document.getElementById(toggleBtn.dataset.target);
            if (!input) return;
            const icon = toggleBtn.querySelector('i');
            if (input.type === 'password') {
                input.type = 'text';
                if (icon) { icon.classList.remove('fa-eye'); icon.classList.add('fa-eye-slash'); }
            } else {
                input.type = 'password';
                if (icon) { icon.classList.remove('fa-eye-slash'); icon.classList.add('fa-eye'); }
            }
        });

        // 点击用户名打开密码 Modal
        const usernameDisplay = document.getElementById('usernameDisplay');
        if (usernameDisplay) {
            usernameDisplay.addEventListener('click', function (e) {
                e.preventDefault();
                const modal = document.getElementById('selfPasswordModal');
                if (modal) modal.classList.remove('hidden');
            });
        }

        // 取消按钮
        const cancelBtn = document.getElementById('cancelSelfPasswordBtn');
        if (cancelBtn) {
            cancelBtn.addEventListener('click', function () {
                const modal = document.getElementById('selfPasswordModal');
                if (modal) modal.classList.add('hidden');
            });
        }

        // 表单提交
        const passwordForm = document.getElementById('selfPasswordForm');
        if (passwordForm) {
            passwordForm.addEventListener('submit', async function (e) {
                e.preventDefault();
                const errorEl = document.getElementById('selfPasswordFormError');
                if (errorEl) errorEl.classList.add('hidden');
                const newPassword = document.getElementById('selfNewPassword').value;
                if (newPassword.length < 8) {
                    if (errorEl) { errorEl.textContent = '新密码长度至少为8位'; errorEl.classList.remove('hidden'); }
                    return;
                }
                try {
                    if (typeof changeSelfPassword !== 'function') {
                        throw new Error('密码修改功能未就绪，请刷新页面后重试');
                    }
                    const res = await changeSelfPassword(newPassword);
                    if (res.success) {
                        const modal = document.getElementById('selfPasswordModal');
                        if (modal) modal.classList.add('hidden');
                        alert('密码修改成功');
                    } else {
                        throw new Error(res.message || '密码修改失败');
                    }
                } catch (err) {
                    if (errorEl) { errorEl.textContent = err.message || '修改失败'; errorEl.classList.remove('hidden'); }
                }
            });
        }
    }

    function bindAiChat() {
        if (typeof getUserRole !== 'function' || !getUserRole()) {
            return; // 未登录用户不初始化 AI 聊天
        }

        const fab = document.getElementById('aiChatFab');
        const dialog = document.getElementById('aiChatDialog');
        if (!fab || !dialog) return;

        fab.classList.remove('hidden');
        dialog.classList.add('hidden-dialog');

        const closeBtn = document.getElementById('aiChatCloseBtn');
        const clearBtn = document.getElementById('aiChatClearBtn');
        const messagesEl = document.getElementById('aiChatMessages');
        const inputEl = document.getElementById('aiChatInput');
        const sendBtn = document.getElementById('aiChatSendBtn');

        let isOpen = false;
        let isLoading = false;
        var conversationHistory = [];

        function openDialog() {
            isOpen = true;
            dialog.classList.remove('hidden-dialog');
            dialog.classList.add('visible-dialog');
            fab.classList.add('hidden');
            if (inputEl) inputEl.focus();
        }

        function closeDialog() {
            isOpen = false;
            dialog.classList.remove('visible-dialog');
            dialog.classList.add('hidden-dialog');
            fab.classList.remove('hidden');
        }

        if (fab) fab.addEventListener('click', openDialog);
        if (closeBtn) closeBtn.addEventListener('click', closeDialog);

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && isOpen) {
                closeDialog();
            }
        });

        if (clearBtn) {
            clearBtn.addEventListener('click', function () {
                conversationHistory = [];
                if (messagesEl) messagesEl.innerHTML = '';
                addBotMsg('对话已清空，请问新的问题吧。');
            });
        }

        function escapeHtml(text) {
            var div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        function scrollToBottom() {
            if (messagesEl) messagesEl.scrollTop = messagesEl.scrollHeight;
        }

        function addUserMsg(text) {
            var div = document.createElement('div');
            div.className = 'flex justify-end';
            div.innerHTML = '<div class="bg-primary text-white px-4 py-2 rounded-2xl rounded-br-none max-w-[85%] text-sm">' + escapeHtml(text) + '</div>';
            if (messagesEl) { messagesEl.appendChild(div); scrollToBottom(); }
        }

        function addBotMsg(text) {
            var div = document.createElement('div');
            div.className = 'flex justify-start';
            div.innerHTML = '<div class="bg-gray-100 text-gray-700 px-4 py-2 rounded-2xl rounded-bl-none max-w-[85%] text-sm bot-msg">' + text + '</div>';
            if (messagesEl) { messagesEl.appendChild(div); scrollToBottom(); }
        }

        function addLoadingMsg() {
            var div = document.createElement('div');
            div.className = 'flex justify-start';
            div.id = 'aiLoadingMsg';
            div.innerHTML = '<div class="bg-gray-100 px-4 py-3 rounded-2xl rounded-bl-none flex items-center space-x-1.5">' +
                '<span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span>' +
                '<span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span>' +
                '<span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span></div>';
            if (messagesEl) { messagesEl.appendChild(div); scrollToBottom(); }
        }

        function removeLoadingMsg() {
            var el = document.getElementById('aiLoadingMsg');
            if (el) el.remove();
        }

        async function sendQuestion() {
            var question = inputEl ? inputEl.value.trim() : '';
            if (!question || isLoading) return;

            isLoading = true;
            if (sendBtn) sendBtn.disabled = true;
            if (inputEl) { inputEl.value = ''; inputEl.focus(); }

            addUserMsg(question);
            addLoadingMsg();

            try {
                var token = localStorage.getItem('authToken');
                var response = await fetch('/api/ask', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': 'Bearer ' + (token || '')
                    },
                    body: JSON.stringify({ question: question, history: conversationHistory })
                });

                var result = await response.json();
                removeLoadingMsg();

                if (result.success && result.data) {
                    var d = result.data;
                    var html = escapeHtml(d.answer);
                    if (d.row_count > 0) {
                        html += '<div class="mt-2 pt-2 border-t border-gray-200">' +
                            '<span class="text-xs text-gray-400">查询到 ' + d.row_count + ' 条记录</span>';
                        if (d.rows && d.rows.length > 0 && d.rows.length <= 10) {
                            html += '<div class="mt-1 text-xs overflow-x-auto"><table class="min-w-full border-collapse">';
                            var keys = Object.keys(d.rows[0]);
                            html += '<thead><tr class="bg-gray-50">' + keys.map(function (k) { return '<th class="px-2 py-1 text-left text-gray-500 font-medium border-b">' + escapeHtml(k) + '</th>'; }).join('') + '</tr></thead>';
                            html += '<tbody>' + d.rows.map(function (r) { return '<tr>' + keys.map(function (k) { return '<td class="px-2 py-1 border-b text-gray-600">' + escapeHtml(String(r[k] != null ? r[k] : '')) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody>';
                            html += '</table></div>';
                        }
                        html += '</div>';
                    }
                    addBotMsg(html);
                    conversationHistory.push({ role: 'user', content: question });
                    conversationHistory.push({ role: 'assistant', content: d.answer });
                } else {
                    addBotMsg('抱歉，查询失败：' + escapeHtml(result.message || '未知错误'));
                }
            } catch (err) {
                removeLoadingMsg();
                addBotMsg('请求失败：' + escapeHtml(err.message || '网络错误，请稍后重试'));
            } finally {
                isLoading = false;
                if (sendBtn) sendBtn.disabled = false;
                if (inputEl) inputEl.focus();
            }
        }

        if (sendBtn) sendBtn.addEventListener('click', sendQuestion);
        if (inputEl) {
            inputEl.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    sendQuestion();
                }
            });
        }
    }
})();
