        /**
         * 格式化日期
         */
        function formatDate(dateString, format = 'yyyy-mm-dd') {
            if (!dateString) return '-';

            try {
                const date = new Date(dateString);
                if (isNaN(date.getTime())) return dateString;

                const year = date.getFullYear();
                const month = String(date.getMonth() + 1).padStart(2, '0');
                const day = String(date.getDate()).padStart(2, '0');

                return format === 'mm-dd' ? `${month}-${day}` : `${year}-${month}-${day}`;
            } catch (error) {
                return dateString;
            }
        }

        /**
         * 格式化数字（千分位）
         */
        function formatNumber(num, fractionDigits = 2) {
            if (typeof num !== 'number') return '0';
            return num.toLocaleString('zh-CN', {
                minimumFractionDigits: fractionDigits,
                maximumFractionDigits: fractionDigits
            });
        }

        /**
         * 显示加载状态
         */
        function showLoading() {
            document.getElementById('loadingState').classList.remove('hidden');
            document.getElementById('dataSection').classList.add('hidden');
            document.getElementById('statisticsSection').classList.add('hidden');
            document.getElementById('errorState').classList.add('hidden');
        }

        function showDetailLoading() {
            document.getElementById('detailLoadingState').classList.remove('hidden');
            document.getElementById('detailDataSection').classList.add('hidden');
            document.getElementById('detailErrorState').classList.add('hidden');
        }

        /**
         * 隐藏加载状态
         */
        function hideLoading() {
            document.getElementById('loadingState').classList.add('hidden');
        }

        function hideDetailLoading() {
            document.getElementById('detailLoadingState').classList.add('hidden');
        }

        /**
         * 显示错误状态
         */
        function showError(message) {
            document.getElementById('errorState').classList.remove('hidden');
            document.getElementById('errorMessage').textContent = message;
            document.getElementById('loadingState').classList.add('hidden');
        }

        function showDetailError(message) {
            document.getElementById('detailErrorState').classList.remove('hidden');
            document.getElementById('detailErrorMessage').textContent = message;
            document.getElementById('detailLoadingState').classList.add('hidden');
            document.getElementById('detailDataSection').classList.add('hidden');
        }

        /**
         * 隐藏错误状态
         */
        function hideError() {
            document.getElementById('errorState').classList.add('hidden');
        }

        /**
         * 显示通知
         */
        function showNotification(message, type = 'info') {
            const notification = document.createElement('div');
            notification.className = 'fixed inset-0 z-50 flex items-center justify-center transition-all duration-300 opacity-0';

            const box = document.createElement('div');
            box.className = 'px-6 py-4 rounded-lg shadow-lg transform transition-all duration-300 scale-95';

            if (type === 'success') {
                box.classList.add('bg-green-500', 'text-white');
                box.innerHTML = `<i class="fa fa-check-circle mr-2"></i>${message}`;
            } else if (type === 'error') {
                box.classList.add('bg-red-500', 'text-white');
                box.innerHTML = `<i class="fa fa-exclamation-circle mr-2"></i>${message}`;
            } else {
                box.classList.add('bg-blue-500', 'text-white');
                box.innerHTML = `<i class="fa fa-info-circle mr-2"></i>${message}`;
            }

            notification.appendChild(box);
            document.body.appendChild(notification);

            setTimeout(() => {
                notification.classList.remove('opacity-0');
                box.classList.remove('scale-95');
                box.classList.add('scale-100');
            }, 10);

            setTimeout(() => {
                notification.classList.add('opacity-0');
                box.classList.add('scale-95');
                setTimeout(() => {
                    notification.remove();
                }, 300);
            }, 3000);
        }

