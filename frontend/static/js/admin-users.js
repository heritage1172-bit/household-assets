        // ==================== 用户管理 ====================
        // 密码显示/隐藏切换
        document.addEventListener('click', function(e) {
            const toggleBtn = e.target.closest('.toggle-password');
            if (!toggleBtn) return;
            const targetId = toggleBtn.dataset.target;
            const input = document.getElementById(targetId);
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

        function showModal(title, user) {
            document.getElementById('modalTitle').textContent = title;
            document.getElementById('formError').classList.add('hidden');
            const pwdInput = document.getElementById('formPassword');
            if (user) {
                document.getElementById('editUsername').value = user.username;
                document.getElementById('formUsername').value = user.username;
                document.getElementById('formUsername').disabled = true;
                pwdInput.value = '';
                pwdInput.placeholder = '••••••••';
                pwdInput.required = false;
                document.getElementById('formRole').value = user.role || 'user';
            } else {
                document.getElementById('editUsername').value = '';
                document.getElementById('formUsername').value = '';
                document.getElementById('formUsername').disabled = false;
                pwdInput.value = '';
                pwdInput.placeholder = '';
                pwdInput.required = true;
                document.getElementById('formRole').value = 'user';
            }
            // 重置密码框为隐藏状态
            pwdInput.type = 'password';
            const toggleIcon = document.querySelector('.toggle-password[data-target="formPassword"] i');
            if (toggleIcon) { toggleIcon.classList.remove('fa-eye-slash'); toggleIcon.classList.add('fa-eye'); }
            document.getElementById('userModal').classList.remove('hidden');
        }

        function hideModal() { document.getElementById('userModal').classList.add('hidden'); }

        async function loadUsers() {
            document.getElementById('loadingState').classList.remove('hidden');
            document.getElementById('userTableContainer').classList.add('hidden');
            try {
                const data = await getUsers();
                if (data.success) { renderUsers(data.data || []); }
                else { throw new Error(data.message || '加载失败'); }
            } catch (e) {
                showAlertDialog('加载用户列表失败: ' + e.message);
            } finally {
                document.getElementById('loadingState').classList.add('hidden');
                document.getElementById('userTableContainer').classList.remove('hidden');
            }
        }

        function renderUsers(users) {
            const tbody = document.getElementById('userTableBody');
            tbody.innerHTML = '';
            if (!users.length) { document.getElementById('emptyState').classList.remove('hidden'); return; }
            document.getElementById('emptyState').classList.add('hidden');
            users.forEach(u => {
                const tr = document.createElement('tr');
                const isDisabled = u.status === 'disabled';
                const statusBadge = isDisabled
                    ? '<span class="px-2 py-1 rounded text-xs bg-red-100 text-red-800">已禁用</span>'
                    : '<span class="px-2 py-1 rounded text-xs bg-green-100 text-green-800">正常</span>';
                const toggleBtn = u.role === 'admin'
                    ? '<span class="inline-block text-gray-400 mr-6 text-center w-14 align-middle">—</span>'
                    : (isDisabled
                        ? '<button class="enable-btn text-green-600 hover:underline mr-6" data-user="' + u.username + '">启用</button>'
                        : '<button class="disable-btn text-orange-600 hover:underline mr-6" data-user="' + u.username + '">禁用</button>');
                tr.innerHTML =
                    '<td class="px-3 py-2 text-sm text-gray-900">' + u.username + '</td>' +
                    '<td class="px-3 py-2 text-sm"><span class="px-2 py-1 rounded text-xs ' + (u.role === 'admin' ? 'bg-purple-100 text-purple-800' : 'bg-gray-100 text-gray-800') + '">' + (u.role === 'admin' ? '管理员' : '普通用户') + '</span></td>' +
                    '<td class="px-3 py-2 text-sm">' + statusBadge + '</td>' +
                    '<td class="px-3 py-2 text-sm">' +
                        '<button class="edit-btn text-primary hover:underline mr-6" data-user="' + u.username + '" data-role="' + u.role + '">编辑</button>' +
                        toggleBtn +
                        '<button class="delete-btn text-danger hover:underline" data-user="' + u.username + '">删除</button>' +
                    '</td>';
                tbody.appendChild(tr);
            });
            tbody.querySelectorAll('.edit-btn').forEach(btn => {
                btn.addEventListener('click', () => showModal('编辑用户', { username: btn.dataset.user, role: btn.dataset.role }));
            });
            tbody.querySelectorAll('.delete-btn').forEach(btn => {
                btn.addEventListener('click', () => confirmDeleteUser(btn.dataset.user));
            });
            tbody.querySelectorAll('.disable-btn').forEach(btn => {
                btn.addEventListener('click', () => toggleStatus(btn.dataset.user, 'disabled'));
            });
            tbody.querySelectorAll('.enable-btn').forEach(btn => {
                btn.addEventListener('click', () => toggleStatus(btn.dataset.user, 'active'));
            });
        }

        function toggleStatus(username, newStatus) {
            const actionLabel = newStatus === 'disabled' ? '禁用' : '启用';
            showConfirmDialog('确定要' + actionLabel + '用户 "' + username + '" 吗？', async function() {
                try {
                    await toggleUserStatus(username, newStatus);
                    loadUsers();
                } catch (e) {
                    showAlertDialog(actionLabel + '失败: ' + (e.message || '未知错误'));
                }
            });
        }

        async function confirmDeleteUser(username) {
            try {
                const bindingResult = await getBindings('', '', username);
                const bindings = bindingResult.success ? (bindingResult.data || []) : [];
                if (bindings.length > 0) {
                    showAlertDialog('该用户已用于账户比例计算，不能删除。用户：' + username + '。请先删除或调整相关比例设置。');
                    return;
                }
            } catch (e) {
                showAlertDialog('检查账户比例设置失败: ' + e.message);
                return;
            }
            deleteTarget = username;
            showDeleteConfirm(`确定要删除用户 "${username}" 吗？此操作不可撤销。`, async function() {
                try { await deleteUser(deleteTarget); deleteTarget = null; loadUsers(); }
                catch (e) { showAlertDialog('删除失败: ' + e.message); }
            });
        }

        document.getElementById('addUserBtn').addEventListener('click', () => showModal('添加用户'));
        document.getElementById('cancelBtn').addEventListener('click', hideModal);

        document.getElementById('userForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            const errorEl = document.getElementById('formError');
            errorEl.classList.add('hidden');
            const editUser = document.getElementById('editUsername').value;
            const username = document.getElementById('formUsername').value.trim();
            const password = document.getElementById('formPassword').value;
            if (!editUser && password.length < 8) {
                errorEl.textContent = '密码长度至少为8位';
                errorEl.classList.remove('hidden'); return;
            }
            const role = document.getElementById('formRole').value;
            const payload = { username, role };
            if (password) payload.password = password;
            try {
                if (editUser) { await updateUser(editUser, payload); }
                else {
                    if (!password) { errorEl.textContent = '请输入密码'; errorEl.classList.remove('hidden'); return; }
                    payload.password = password;
                    await createUser(payload);
                }
                hideModal(); loadUsers();
            } catch (e) {
                errorEl.textContent = e.message || '保存失败';
                errorEl.classList.remove('hidden');
            }
        });

        // ==================== 修改密码 Modal ====================
        function showPasswordModal(username) {
            document.getElementById('passwordUsername').value = username;
            document.getElementById('passwordUsernameDisplay').textContent = username;
            document.getElementById('newPassword').value = '';
            document.getElementById('passwordFormError').classList.add('hidden');
            document.getElementById('passwordModal').classList.remove('hidden');
        }

        function hidePasswordModal() {
            document.getElementById('passwordModal').classList.add('hidden');
        }

        document.getElementById('cancelPasswordBtn').addEventListener('click', hidePasswordModal);
        document.getElementById('passwordForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            const errorEl = document.getElementById('passwordFormError');
            errorEl.classList.add('hidden');
            const username = document.getElementById('passwordUsername').value;
            const password = document.getElementById('newPassword').value;
            if (password.length < 8) {
                errorEl.textContent = '密码长度至少为8位';
                errorEl.classList.remove('hidden'); return;
            }
            try {
                await updateUser(username, { password });
                hidePasswordModal();
                showAlertDialog('密码修改成功');
            } catch (e) {
                errorEl.textContent = e.message || '修改失败';
                errorEl.classList.remove('hidden');
            }
        });

        // ==================== 修改自己密码 Modal ====================
        function showSelfPasswordModal() {
            document.getElementById('selfNewPassword').value = '';
            document.getElementById('selfPasswordFormError').classList.add('hidden');
            var input = document.getElementById('selfNewPassword');
            input.type = 'password';
            var icon = document.querySelector('.toggle-password[data-target="selfNewPassword"] i');
            if (icon) { icon.classList.remove('fa-eye-slash'); icon.classList.add('fa-eye'); }
            document.getElementById('selfPasswordModal').classList.remove('hidden');
        }

        function hideSelfPasswordModal() {
            document.getElementById('selfPasswordModal').classList.add('hidden');
        }

        document.getElementById('usernameDisplay').addEventListener('click', function(e) {
            e.preventDefault();
            showSelfPasswordModal();
        });

        document.getElementById('cancelSelfPasswordBtn').addEventListener('click', hideSelfPasswordModal);
        document.getElementById('selfPasswordForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            const errorEl = document.getElementById('selfPasswordFormError');
            errorEl.classList.add('hidden');
            const newPassword = document.getElementById('selfNewPassword').value;
            if (newPassword.length < 8) {
                errorEl.textContent = '新密码长度至少为8位';
                errorEl.classList.remove('hidden'); return;
            }
            try {
                const res = await changeSelfPassword(newPassword);
                if (res.success) {
                    hideSelfPasswordModal();
                    showAlertDialog('密码修改成功');
                } else {
                    throw new Error(res.message || '密码修改失败');
                }
            } catch (e) {
                errorEl.textContent = e.message || '修改失败';
                errorEl.classList.remove('hidden');
            }
        });

        // ==================== 登录日志 ====================
        var logPage = 0;
        var logPageSize = 20;
        var logTotal = 0;
        var logFilterUsername = '';

        async function loadLoginLogs() {
            document.getElementById('logLoadingState').classList.remove('hidden');
            document.getElementById('logTableContainer').classList.add('hidden');
            try {
                var params = { page: logPage, page_size: logPageSize };
                if (logFilterUsername) params.username = logFilterUsername;
                var data = await getLoginLogs(params);
                if (data.success) {
                    logTotal = data.data.total || 0;
                    renderLoginLogs(data.data.records || []);
                    updatePagination('logPagination', logPage, logPageSize, logTotal);
                } else {
                    throw new Error(data.message || '加载失败');
                }
            } catch (e) {
                showAlertDialog('加载登录日志失败: ' + e.message);
            } finally {
                document.getElementById('logLoadingState').classList.add('hidden');
                document.getElementById('logTableContainer').classList.remove('hidden');
            }
        }

        function renderLoginLogs(records) {
            var tbody = document.getElementById('logTableBody');
            tbody.innerHTML = '';
            if (!records.length) {
                document.getElementById('logEmptyState').classList.remove('hidden');
                return;
            }
            document.getElementById('logEmptyState').classList.add('hidden');
            records.forEach(function(r) {
                var tr = document.createElement('tr');
                var resultBg = r['登录结果'] === '成功' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800';
                tr.innerHTML =
                    '<td class="px-3 py-2 text-sm text-gray-900">' + (r['用户'] || '') + '</td>' +
                    '<td class="px-3 py-2 text-sm text-gray-600">' + (r['登录时间'] || '') + '</td>' +
                    '<td class="px-3 py-2 text-sm text-gray-500 font-mono text-xs">' + (r['IP地址'] || '-') + '</td>' +
                    '<td class="px-3 py-2 text-sm"><span class="px-2 py-0.5 rounded text-xs ' + resultBg + '">' + (r['登录结果'] || '') + '</span></td>' +
                    '<td class="px-3 py-2 text-sm"><button class="log-detail-btn text-primary hover:underline text-xs" data-log-id="' + r.id + '">详情</button></td>';
                tbody.appendChild(tr);
            });
            tbody.querySelectorAll('.log-detail-btn').forEach(function(btn) {
                btn.addEventListener('click', function() {
                    showLogDetail(parseInt(this.dataset.logId));
                });
            });
        }

        async function showLogDetail(logId) {
            var modal = document.getElementById('logDetailModal');
            document.getElementById('logDetailUser').textContent = '加载中...';
            document.getElementById('logDetailTime').textContent = '';
            document.getElementById('logDetailIp').textContent = '';
            document.getElementById('logDetailUa').textContent = '';
            document.getElementById('logDetailResult').textContent = '';
            modal.classList.remove('hidden');
            try {
                var data = await getLoginLogDetail(logId);
                if (data.success) {
                    var r = data.data;
                    document.getElementById('logDetailUser').textContent = r['用户'] || '-';
                    document.getElementById('logDetailTime').textContent = r['登录时间'] || '-';
                    document.getElementById('logDetailIp').textContent = r['IP地址'] || '-';
                    document.getElementById('logDetailUa').textContent = r['浏览器信息'] || '-';
                    var resultEl = document.getElementById('logDetailResult');
                    resultEl.textContent = r['登录结果'] || '-';
                    if (r['登录结果'] === '成功') {
                        resultEl.className = 'text-sm px-2 py-0.5 rounded text-xs bg-green-100 text-green-800';
                    } else {
                        resultEl.className = 'text-sm px-2 py-0.5 rounded text-xs bg-red-100 text-red-800';
                    }
                } else {
                    throw new Error(data.message || '加载失败');
                }
            } catch (e) {
                showAlertDialog('加载日志详情失败: ' + e.message);
                modal.classList.add('hidden');
            }
        }

        function hideLogDetailModal() {
            document.getElementById('logDetailModal').classList.add('hidden');
        }

        document.getElementById('closeLogDetailBtn').addEventListener('click', hideLogDetailModal);
        document.getElementById('logDetailModal').querySelector('.modal-backdrop').addEventListener('click', hideLogDetailModal);

        // 筛选按钮
        document.getElementById('logFilterBtn').addEventListener('click', function() {
            logFilterUsername = document.getElementById('logFilterUsername').value.trim();
            logPage = 0;
            loadLoginLogs();
        });

        // 回车筛选
        document.getElementById('logFilterUsername').addEventListener('keydown', function(e) {
            if (e.key === 'Enter') {
                logFilterUsername = this.value.trim();
                logPage = 0;
                loadLoginLogs();
            }
        });

        // 分页渲染
        renderPagination('logPagination');

        // 分页事件绑定
        bindPaginationEvents('logPagination', {
            onFirst: function() { logPage = 0; loadLoginLogs(); },
            onPrev: function() { if (logPage > 0) { logPage--; loadLoginLogs(); } },
            onNext: function() { if ((logPage + 1) * logPageSize < logTotal) { logPage++; loadLoginLogs(); } },
            onLast: function() { var lastPage = Math.max(0, Math.ceil(logTotal / logPageSize) - 1); logPage = lastPage; loadLoginLogs(); },
            onPageSizeChange: function(size) { logPageSize = size; logPage = 0; loadLoginLogs(); }
        });

        // 初始加载登录日志
        loadLoginLogs();

