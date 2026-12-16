        // 全局变量（共享状态，多个页面模块引用）
        // API 缓存模块：缓存 /api/init 等结果，避免子页面切换时重复请求
        const apiCache = (function() {
            const store = {};
            const TTL = 60000; // 1 分钟 TTL
            return {
                get: function(key) {
                    const entry = store[key];
                    if (entry && (Date.now() - entry.ts) < TTL) return entry.data;
                    return null;
                },
                set: function(key, data) {
                    store[key] = { data: data, ts: Date.now() };
                },
                clear: function() { for (var k in store) delete store[k]; }
            };
        })();

        let originalDropdownData = {
            accounts: [],
            holders: [],
            names: [],
            portfolio_types: [],
            portfolio_subtypes: []
        };
        let allData = []; // 存储所有数据用于排序
        let currentFilteredData = []; // 存储组合类型/账户/持有人筛选后的有效数据
        const DEFAULT_SORT_RULE = { field: '日收益', direction: 'desc' };
        let currentSortRule = { ...DEFAULT_SORT_RULE };
        let detailCodeNamePairs = [];
        let detailCurrentFilteredData = [];
        let detailFilterOptionsLoaded = false;
        let eventsInitialized = false;
        let sortingInitialized = false;
        let detailEventsInitialized = false;
        const DETAIL_DEFAULT_SORT_RULE = { field: '日期', direction: 'desc' };
        let detailCurrentSortRule = { ...DETAIL_DEFAULT_SORT_RULE };
        const DETAIL_DEFAULT_PAGE_SIZE = 100;
        let detailCurrentPage = 1;
        let detailPageSize = DETAIL_DEFAULT_PAGE_SIZE;
        let detailTotalPages = 0;
        let detailTotalRecords = 0;
        let detailCurrentCurrency = '人民币';

        // 页面加载时优先校验登录状态（核心逻辑）
