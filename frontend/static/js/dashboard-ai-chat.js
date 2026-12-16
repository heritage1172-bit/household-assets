    (function() {
        const fab = document.getElementById('aiChatFab');
        const dialog = document.getElementById('aiChatDialog');

        if (!getUserRole()) {
            return; // 未登录用户不初始化 AI 聊天
        }

        fab.classList.remove('hidden');
        dialog.classList.add('hidden-dialog');

        const closeBtn = document.getElementById('aiChatCloseBtn');
        const clearBtn = document.getElementById('aiChatClearBtn');
        const messagesEl = document.getElementById('aiChatMessages');
        const inputEl = document.getElementById('aiChatInput');
        const sendBtn = document.getElementById('aiChatSendBtn');

        let isOpen = false;
        let isLoading = false;
        let conversationHistory = [];

        function openDialog() {
            isOpen = true;
            dialog.classList.remove('hidden-dialog');
            dialog.classList.add('visible-dialog');
            fab.classList.add('hidden');
            inputEl.focus();
        }

        function closeDialog() {
            isOpen = false;
            dialog.classList.remove('visible-dialog');
            dialog.classList.add('hidden-dialog');
            fab.classList.remove('hidden');
        }

        fab.addEventListener('click', openDialog);
        closeBtn.addEventListener('click', closeDialog);

        // ESC 关闭
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && isOpen) {
                closeDialog();
            }
        });

        // 清空对话
        clearBtn.addEventListener('click', function() {
            conversationHistory = [];
            messagesEl.innerHTML = '';
            addBotMsg('对话已清空，请问新的问题吧。');
        });

        function addUserMsg(text) {
            const div = document.createElement('div');
            div.className = 'flex justify-end';
            div.innerHTML = `<div class="bg-primary text-white px-4 py-2 rounded-2xl rounded-br-none max-w-[85%] text-sm">${escapeHtml(text)}</div>`;
            messagesEl.appendChild(div);
            scrollToBottom();
        }

        function addBotMsg(text) {
            const div = document.createElement('div');
            div.className = 'flex justify-start';
            div.innerHTML = `<div class="bg-gray-100 text-gray-700 px-4 py-2 rounded-2xl rounded-bl-none max-w-[85%] text-sm bot-msg">${text}</div>`;
            messagesEl.appendChild(div);
            scrollToBottom();
        }

        function addLoadingMsg() {
            const div = document.createElement('div');
            div.className = 'flex justify-start';
            div.id = 'aiLoadingMsg';
            div.innerHTML = `<div class="bg-gray-100 px-4 py-3 rounded-2xl rounded-bl-none flex items-center space-x-1.5">
                <span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span>
                <span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span>
                <span class="ai-typing-dot w-2 h-2 bg-gray-400 rounded-full inline-block"></span>
            </div>`;
            messagesEl.appendChild(div);
            scrollToBottom();
        }

        function removeLoadingMsg() {
            const el = document.getElementById('aiLoadingMsg');
            if (el) el.remove();
        }

        function scrollToBottom() {
            messagesEl.scrollTop = messagesEl.scrollHeight;
        }

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        async function sendQuestion() {
            const question = inputEl.value.trim();
            if (!question || isLoading) return;

            isLoading = true;
            sendBtn.disabled = true;
            inputEl.value = '';
            inputEl.focus();

            addUserMsg(question);
            addLoadingMsg();

            try {
                const response = await fetch('/api/ask', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': 'Bearer ' + localStorage.getItem('authToken')
                    },
                    body: JSON.stringify({ question: question, history: conversationHistory })
                });

                const result = await response.json();
                removeLoadingMsg();

                if (result.success && result.data) {
                    const d = result.data;
                    let html = escapeHtml(d.answer);
                    // 如果有数据行，添加可折叠的数据表格
                    if (d.row_count > 0) {
                        html += `<div class="mt-2 pt-2 border-t border-gray-200">
                            <span class="text-xs text-gray-400">查询到 ${d.row_count} 条记录</span>`;
                        if (d.rows && d.rows.length > 0 && d.rows.length <= 10) {
                            html += '<div class="mt-1 text-xs overflow-x-auto"><table class="min-w-full border-collapse">';
                            const keys = Object.keys(d.rows[0]);
                            html += '<thead><tr class="bg-gray-50">' + keys.map(k => `<th class="px-2 py-1 text-left text-gray-500 font-medium border-b">${escapeHtml(k)}</th>`).join('') + '</tr></thead>';
                            html += '<tbody>' + d.rows.map(r => '<tr>' + keys.map(k => `<td class="px-2 py-1 border-b text-gray-600">${escapeHtml(String(r[k] ?? ''))}</td>`).join('') + '</tr>').join('') + '</tbody>';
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
                sendBtn.disabled = false;
                inputEl.focus();
            }
        }

        sendBtn.addEventListener('click', sendQuestion);
        inputEl.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendQuestion();
            }
        });
    })();
