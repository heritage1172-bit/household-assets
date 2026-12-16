/**
 * filter-components.js — 共享筛选组件模块
 * 提供统一的日期选择器、关键词搜索框、下拉框填充等工厂函数
 *
 * 依赖：flatpickr（全局）、api.js（fetchWithErrorHandling, parseResponse, getAvailableDates）
 * 加载顺序：auth.js → api.js → filter-components.js → 页面专属 JS
 */

// ==================== 内部工具函数 ====================

/**
 * 格式化 Date 对象为 YYYY-MM-DD 字符串
 * 直接使用 Date 对象的 getFullYear/getMonth/getDate，避免时区问题
 */
function _fcFormatDate(dateObj) {
    if (!dateObj) return '';
    var y = dateObj.getFullYear();
    var m = String(dateObj.getMonth() + 1).padStart(2, '0');
    var d = String(dateObj.getDate()).padStart(2, '0');
    return y + '-' + m + '-' + d;
}

/**
 * 规范化日期输入字符串
 * 支持：YYYYMMDD, YYYY/M/D, YYYY-M-D, YYYY.M.D
 */
function normalizeDateInput(datestr) {
    if (!datestr || typeof datestr !== 'string') return null;
    var trimmed = datestr.trim();
    if (!trimmed) return null;

    // 单数字：当做日，补充当前年月
    if (/^\d{1,2}$/.test(trimmed)) {
        var now = new Date();
        return now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(parseInt(trimmed)).padStart(2, '0');
    }
    // M/D 格式：补充当前年
    if (/^\d{1,2}\/\d{1,2}$/.test(trimmed)) {
        var parts = trimmed.split('/');
        var now = new Date();
        return now.getFullYear() + '-' + String(parseInt(parts[0])).padStart(2, '0') + '-' + String(parseInt(parts[1])).padStart(2, '0');
    }
    // 8位纯数字：YYYYMMDD
    if (/^\d{8}$/.test(trimmed)) {
        return trimmed.slice(0, 4) + '-' + trimmed.slice(4, 6) + '-' + trimmed.slice(6, 8);
    }
    // 替换分隔符后校验 YYYY-M-D
    var replaced = trimmed.replace(/\./g, '-').replace(/\//g, '-').replace(/\s+/g, '');
    if (/^\d{4}-\d{1,2}-\d{1,2}$/.test(replaced)) {
        var parts = replaced.split('-');
        return parts[0] + '-' + String(parseInt(parts[1])).padStart(2, '0') + '-' + String(parseInt(parts[2])).padStart(2, '0');
    }
    return null;
}

/**
 * 注入日期选择器交易日标记样式（仅首次调用时注入一次）
 */
var _fcStylesInjected = false;
function _fcInjectDatePickerStyles() {
    if (_fcStylesInjected) return;
    _fcStylesInjected = true;

    var style = document.createElement('style');
    style.id = 'fc-datepicker-styles';
    style.textContent = [
        '.flatpickr-day.fc-trade-date { background-color: rgba(30, 64, 175, 0.2); }',
        '.flatpickr-day.fc-trade-date:hover { background-color: rgba(30, 64, 175, 0.4); }',
        '.flatpickr-day.fc-disabled-date { background-color: #f3f4f6; text-decoration: line-through; color: #9ca3af; }',
        '.flatpickr-day.selected { background-color: #1e40af !important; color: white !important; }'
    ].join('\n');
    document.head.appendChild(style);
}

// ==================== 日期选择器 ====================

/**
 * 创建统一的日期选择器
 *
 * @param {string|Element} el - CSS 选择器或 DOM 元素
 * @param {object} options
 *   mode: 'single'（默认）| 'range'
 *   restrictToTradeDates: boolean（默认 false）— 是否限制为有效交易日
 *   availableDates: string[] — 预加载的可用日期列表（仅 restrictToTradeDates=true 时有效，跳过 fetch）
 *   allowInput: boolean（默认 false）— 是否允许手动输入多种日期格式
 *   defaultDate: string|null
 *   maxDate: string|null — 'today' 表示今天
 *   minDate: string|null
 *   placeholder: string
 *   onChange: function(dateStr, instance) — 日期变化回调
 *   onReady: function(instance) — 初始化完成回调
 *
 * @returns {object|Array} flatpickr 实例（range 模式返回 [startPicker, endPicker]）
 */
function createDatePicker(el, options) {
    var opts = options || {};
    var element = typeof el === 'string' ? document.querySelector(el) : el;
    if (!element) return null;

    // --- 处理 range 模式 ---
    if (opts.mode === 'range') {
        return _createDateRangePicker(el, opts);
    }

    // --- 处理限制交易日模式 ---
    if (opts.restrictToTradeDates) {
        return _createTradeDatePicker(element, opts);
    }

    // --- 处理普通日期选择器 ---
    return _createSimpleDatePicker(element, opts);
}

/**
 * 普通日期选择器（不限制交易日）
 */
function _createSimpleDatePicker(element, opts) {
    var config = {
        locale: 'zh',
        dateFormat: 'Y-m-d'
    };

    if (opts.defaultDate) config.defaultDate = opts.defaultDate;
    if (opts.placeholder) config.altInput = true; // 用 flatpickr 的 altInput 显示 placeholder 不太方便，直接设

    // maxDate
    if (opts.maxDate === 'today') {
        config.maxDate = new Date();
    } else if (opts.maxDate) {
        config.maxDate = opts.maxDate;
    }

    if (opts.minDate) config.minDate = opts.minDate;

    // allowInput
    if (opts.allowInput) {
        config.allowInput = true;
        config.parseDate = function(datestr) {
            var normalized = normalizeDateInput(datestr);
            if (!normalized) return null;
            var parts = normalized.split('-');
            if (parts.length === 3) {
                return new Date(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2]));
            }
            return null;
        };
    }

    if (opts.onChange) {
        config.onChange = function(selectedDates, dateStr) {
            opts.onChange(dateStr, this);
        };
    }

    if (opts.onReady) {
        config.onReady = function(selectedDates, dateStr, instance) {
            opts.onReady(instance);
        };
    }

    if (opts.onClose) {
        config.onClose = function(selectedDates, dateStr, instance) {
            opts.onClose(selectedDates, dateStr, instance);
        };
    }

    return flatpickr(element, config);
}

/**
 * 限制交易日的日期选择器
 * 异步获取 /api/available-dates 后初始化 flatpickr
 */
function _createTradeDatePicker(element, opts) {
    _fcInjectDatePickerStyles();

    // 如果提供了预加载的日期列表，直接使用；否则异步获取
    if (opts.availableDates && Array.isArray(opts.availableDates) && opts.availableDates.length > 0) {
        _initTradeDatePicker(element, opts, opts.availableDates);
        return null;
    }

    if (typeof getAvailableDates !== 'function') {
        console.warn('filter-components: getAvailableDates 不可用，回退为普通日期选择器');
        return _createSimpleDatePicker(element, opts);
    }

    getAvailableDates().then(function(resp) {
        var availableDates = (resp && resp.success && Array.isArray(resp.data)) ? resp.data : [];
        _initTradeDatePicker(element, opts, availableDates);
    }).catch(function(err) {
        console.warn('filter-components: 获取可用日期失败，回退为普通日期选择器', err);
        return _createSimpleDatePicker(element, opts);
    });

    return null;
}

function _initTradeDatePicker(element, opts, availableDates) {
    var availableDatesSet = {};
    availableDates.forEach(function(d) { availableDatesSet[d] = true; });

    // 销毁已有的 flatpickr 实例（如有）
    if (element._flatpickr) {
        element._flatpickr.destroy();
    }

    var config = {
        locale: 'zh',
        dateFormat: 'Y-m-d'
    };

    // 设置默认值和范围
    if (opts.defaultDate) {
        config.defaultDate = opts.defaultDate;
    } else if (availableDates.length > 0) {
        config.defaultDate = availableDates[0];
    }

    if (availableDates.length > 0) {
        config.minDate = availableDates[availableDates.length - 1];
        config.maxDate = availableDates[0];
    }

    // disable 不在列表中的日期
    config.disable = [
        function(date) {
            var dateStr = _fcFormatDate(date);
            return !availableDatesSet[dateStr];
        }
    ];

    // 自定义日期样式
    config.onDayCreate = function(dObj, dStr, fp, dayElem) {
        var dateStr = _fcFormatDate(dayElem.dateObj);
        if (availableDatesSet[dateStr]) {
            dayElem.classList.add('fc-trade-date');
        } else {
            dayElem.classList.add('fc-disabled-date');
        }
    };

    if (opts.onChange) {
        config.onChange = function(selectedDates, dateStr) {
            opts.onChange(dateStr, this);
        };
    }

    if (opts.onReady) {
        config.onReady = function(selectedDates, dateStr, instance) {
            opts.onReady(instance);
        };
    }

    if (opts.onClose) {
        config.onClose = function(selectedDates, dateStr, instance) {
            opts.onClose(selectedDates, dateStr, instance);
        };
    }

    return flatpickr(element, config);
}

/**
 * 日期范围选择器（创建两个 flatpickr 实例，start 和 end 联动）
 * el 应为 start 输入框的选择器，end 选择器通过 endEl 选项指定
 */
function _createDateRangePicker(startEl, opts) {
    var startElement = typeof startEl === 'string' ? document.querySelector(startEl) : startEl;
    if (!startElement) return null;

    var endElSelector = opts.endEl;
    var endElement = endElSelector ? (typeof endElSelector === 'string' ? document.querySelector(endElSelector) : endElSelector) : null;

    var fpConfigTemplate = {
        locale: 'zh',
        dateFormat: 'Y-m-d',
        allowInput: !!opts.allowInput
    };

    if (opts.allowInput) {
        fpConfigTemplate.parseDate = function(datestr) {
            var normalized = normalizeDateInput(datestr);
            if (!normalized) return null;
            var parts = normalized.split('-');
            if (parts.length === 3) {
                return new Date(parseInt(parts[0]), parseInt(parts[1]) - 1, parseInt(parts[2]));
            }
            return null;
        };
    }

    var maxDate = opts.maxDate === 'today' ? new Date() : (opts.maxDate || null);

    var startConfig = Object.assign({}, fpConfigTemplate);
    if (opts.defaultDate) startConfig.defaultDate = opts.defaultDate;
    if (maxDate) startConfig.maxDate = maxDate;

    var startPicker = flatpickr(startElement, startConfig);

    var endPicker = null;
    if (endElement) {
        var endConfig = Object.assign({}, fpConfigTemplate);
        if (maxDate) endConfig.maxDate = maxDate;
        endPicker = flatpickr(endElement, endConfig);

        // start 变化时更新 end 的 minDate
        startElement._flatpickr.config.onChange.push(function(selectedDates, dateStr) {
            if (dateStr && endPicker) {
                endPicker.set('minDate', dateStr);
            }
        });

        // end 变化时更新 start 的 maxDate
        endElement._flatpickr.config.onChange.push(function(selectedDates, dateStr) {
            if (dateStr && startPicker) {
                startElement._flatpickr.set('maxDate', dateStr);
            }
        });
    }

    return { startPicker: startPicker, endPicker: endPicker };
}

// ==================== 关键词搜索框 ====================

/**
 * 创建关键词搜索输入框
 *
 * @param {string|Element} el - CSS 选择器或 DOM 元素
 * @param {object} options
 *   datalistId: string — 关联的 <datalist> ID（可选）
 *   placeholder: string（默认"搜索代码/名称..."）
 *   debounceMs: number（默认 300）
 *   onChange: function(keyword) — 输入变化回调
 *   onSearch: function(keyword) — 触发搜索回调（Enter / 失焦）
 *   onClear: function() — 清空回调
 * @returns {object} { el, clear(), getValue(), setValue(val) }
 */
function createKeywordFilter(el, options) {
    var opts = options || {};
    var element = typeof el === 'string' ? document.querySelector(el) : el;
    if (!element) return null;

    var debounceMs = opts.debounceMs || 300;
    var debounceTimer = null;
    var datalistId = opts.datalistId || null;
    var placeholder = opts.placeholder || '搜索代码/名称...';

    element.placeholder = placeholder;
    element.autocomplete = 'off';

    if (datalistId) {
        element.setAttribute('list', datalistId);
    }

    // Debounced input 事件
    element.addEventListener('input', function() {
        var keyword = element.value.trim();
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(function() {
            if (opts.onChange) opts.onChange(keyword);
        }, debounceMs);
    });

    // Enter 键触发搜索
    element.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            clearTimeout(debounceTimer);
            var keyword = element.value.trim();
            if (opts.onSearch) opts.onSearch(keyword);
            if (opts.onChange) opts.onChange(keyword);
        }
    });

    // 从 datalist 中选择后触发
    element.addEventListener('change', function() {
        clearTimeout(debounceTimer);
        var keyword = element.value.trim();
        if (opts.onChange) opts.onChange(keyword);
    });

    return {
        el: element,
        clear: function() {
            element.value = '';
            if (opts.onChange) opts.onChange('');
            if (opts.onClear) opts.onClear();
        },
        getValue: function() { return element.value.trim(); },
        setValue: function(val) { element.value = val || ''; }
    };
}

// ==================== 下拉框（Select）填充 ====================

/**
 * 统一填充 <select> 选项
 *
 * @param {string|Element} el - CSS 选择器或 DOM 元素
 * @param {Array} values - 选项值数组
 * @param {string} placeholder - 默认选项文字（默认"全部"）
 */
function fillFilterSelect(el, values, placeholder) {
    var select = typeof el === 'string' ? document.querySelector(el) : el;
    if (!select || select.tagName !== 'SELECT') return;

    var currentValue = select.value;
    var allLabel = placeholder || '全部';
    var normalizedValues = Array.isArray(values) ? values : [];

    select.innerHTML = '';

    var allOption = document.createElement('option');
    allOption.value = '';
    allOption.textContent = allLabel;
    select.appendChild(allOption);

    normalizedValues.forEach(function(value) {
        var option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        select.appendChild(option);
    });

    // 尝试保持当前选中的值
    if (currentValue && normalizedValues.indexOf(currentValue) !== -1) {
        select.value = currentValue;
    }
}

// ==================== Datalist 填充 ====================

/**
 * 统一填充 <datalist> 选项
 *
 * @param {string|Element} el - CSS 选择器或 DOM 元素
 * @param {Array} values - 选项值数组
 */
function fillFilterDatalist(el, values) {
    var datalist = typeof el === 'string' ? document.querySelector(el) : el;
    if (!datalist) return;

    datalist.innerHTML = '';
    (Array.isArray(values) ? values : []).forEach(function(value) {
        var option = document.createElement('option');
        option.value = value;
        datalist.appendChild(option);
    });
}

// ==================== 筛选值收集 ====================

/**
 * 从容器中收集所有筛选控件的值
 *
 * @param {string|Element} container - 筛选区域容器选择器或元素
 * @param {object} fieldMap - { elementId: apiFieldName } 映射，或 null 使用 data-filter-field 属性
 * @returns {object} { apiFieldName: value, ... }
 */
function collectFilterValues(container, fieldMap) {
    var containerEl = typeof container === 'string' ? document.querySelector(container) : container;
    if (!containerEl) return {};

    var result = {};

    // 如果提供了 fieldMap，按映射收集
    if (fieldMap) {
        Object.keys(fieldMap).forEach(function(elementId) {
            var el = document.getElementById(elementId);
            if (!el) return;
            var value = _getElementValue(el);
            if (value !== '' && value !== null && value !== undefined) {
                result[fieldMap[elementId]] = value;
            }
        });
    } else {
        // 自动扫描所有带 data-filter-field 属性的元素
        var elements = containerEl.querySelectorAll('[data-filter-field]');
        elements.forEach(function(el) {
            var fieldName = el.dataset.filterField;
            var value = _getElementValue(el);
            if (value !== '' && value !== null && value !== undefined) {
                result[fieldName] = value;
            }
        });
    }

    return result;
}

function _getElementValue(el) {
    if (!el) return null;
    var tag = el.tagName.toLowerCase();

    if (tag === 'select') {
        return el.value;
    }
    if (tag === 'input') {
        var type = (el.type || 'text').toLowerCase();
        if (type === 'date' || type === 'text' || type === 'search') {
            return el.value.trim();
        }
        if (type === 'checkbox') {
            return el.checked;
        }
        return el.value.trim();
    }
    return null;
}

// ==================== 筛选按钮状态 ====================

/**
 * Toggle 查询按钮 loading 状态
 *
 * @param {string|Element} container - 筛选区域容器
 * @param {boolean} isLoading
 */
function setFilterLoading(container, isLoading) {
    var containerEl = typeof container === 'string' ? document.querySelector(container) : container;
    if (!containerEl) return;

    var searchBtn = containerEl.querySelector('[data-action="search"]') ||
                    containerEl.querySelector('.filter-search-btn');
    if (!searchBtn) return;

    searchBtn.disabled = !!isLoading;
    if (isLoading) {
        searchBtn.dataset.originalText = searchBtn.innerHTML;
        searchBtn.innerHTML = '<i class="fa fa-spinner fa-spin mr-2"></i>查询中...';
    } else {
        searchBtn.innerHTML = searchBtn.dataset.originalText || searchBtn.innerHTML;
    }
}
