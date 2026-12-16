# 纳税统计持有人联动与同日交易顺序 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为纳税统计增加账户联动的持有人筛选，并让同日买入、红利再投和现金分红在卖出前计入，避免因录入 id 顺序误报“卖出前持仓数量不大于0”。

**Architecture:** 保持现有 `tax_reports` Decimal 状态机和原生 JS 页面结构。后端 options 接口一次返回全部持有人及账户—持有人映射，前端本地联动；统计接口增加参数化 `holder` 条件。纯计算函数用显式操作优先级对同日事件排序，同类事件仍按 id 保持稳定顺序。

**Tech Stack:** Python 3.11、FastAPI、Pydantic v2、MySQL Connector、Decimal、pytest、原生 JavaScript、Tailwind CSS 3.4。

---

## 文件结构

- Modify: `backend/routes/tax_reports.py` — 同日操作优先级、持有人 options 映射和统计 SQL 条件。
- Modify: `backend/models/schemas.py` — `TaxStatisticsParams.holder`。
- Modify: `frontend/analytics.html` — 持有人下拉、账户联动、重置和查询参数。
- Modify: `tests/test_tax_reports.py` — 纯计算、模型、API 和前端回归测试。
- Modify: `frontend/static/css/tailwind.css` — Tailwind 重建生成物。
- Existing spec: `docs/superpowers/specs/2026-12-02-tax-statistics-design.md` — 已更新并确认的新业务规则。

### Task 1: 同日成本事件优先于卖出

**Files:**
- Modify: `backend/routes/tax_reports.py:19-23,83-99`
- Test: `tests/test_tax_reports.py:49-168`

- [ ] **Step 1: 写同日交易顺序失败测试**

在 `TestCalculateTaxStatistics` 中增加：

```python
    def test_same_day_cost_events_are_processed_before_sale(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-06-01", "卖出", 650, 5),
            trade(4, "2026-06-01", "买入", 1000, 10),
            trade(3, "2026-06-01", "红利再投", 220, 2),
            trade(2, "2026-06-01", "现金分红", 20),
        ]

        result = calculate_tax_statistics(rows, 2026)

        sale = next(item for item in result["details"] if item["event_type"] == "卖出")
        assert result["invalid_records"] == 0
        assert sale["status"] == "ok"
        assert sale["average_cost"] == 103.333333
        assert sale["realized_profit"] == 133.33
```

计算依据：同日先累计 `1000 + 220 + 20` 和数量 `10 + 2`，平均成本为 `1240 / 12 = 103.333333...`，卖出盈利为 `650 - 5 × 103.333333... = 133.33`。

- [ ] **Step 2: 运行测试确认当前实现失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestCalculateTaxStatistics::test_same_day_cost_events_are_processed_before_sale -q
```

Expected: FAIL；当前按 `日期, id` 先处理 id=1 的卖出，`status` 为 `invalid`。

- [ ] **Step 3: 实现显式同日操作优先级**

在常量区增加：

```python
OPERATION_PRIORITY = {
    "买入": 0,
    "红利再投": 1,
    "现金分红": 2,
    "卖出": 3,
}
```

把 `calculate_tax_statistics()` 的排序替换为：

```python
    sorted_rows = sorted(
        rows,
        key=lambda row: (
            _date(row["日期"]),
            OPERATION_PRIORITY.get(str(row.get("操作") or ""), len(OPERATION_PRIORITY)),
            int(row.get("id") or 0),
        ),
    )
```

这只改变同一天不同操作类型的处理顺序；不同日期以及同类操作内部仍按 id 排序，持仓状态键保持 `(账户, 持有人, 代码, 清仓次数)`。

- [ ] **Step 4: 运行纯计算测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestCalculateTaxStatistics -q
```

Expected: 全部通过。

### Task 2: 持有人请求参数与账户映射

**Files:**
- Modify: `backend/models/schemas.py:516-527`
- Modify: `backend/routes/tax_reports.py:216-296`
- Test: `tests/test_tax_reports.py:14-24,169-235`

- [ ] **Step 1: 写模型、options 和统计 SQL 失败测试**

扩展模型测试：

```python
        params = schemas.TaxStatisticsParams(
            year=date.today().year,
            account="海外账户",
            holder="甲",
        )
        assert params.holder == "甲"
```

把统计接口测试请求改为：

```python
        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026, "account": "A账户", "holder": "甲"},
            headers=auth_headers_admin,
        )
```

并增加 SQL 断言：

```python
        assert "持有人 = %s" in query
        assert params == ("2026-12-31", "A账户", "甲")
```

把 options 测试第二组数据库结果改为：

```python
        mock_db.fetchall.side_effect = [
            [{"year": 2026}, {"year": 2025}],
            [
                {"账户": "A账户", "持有人": "甲"},
                {"账户": "A账户", "持有人": "乙"},
                {"账户": "B账户", "持有人": "乙"},
                {"账户": "B账户", "持有人": ""},
            ],
        ]
```

期望响应：

```python
        assert response.json()["data"] == {
            "years": [2026, 2025],
            "accounts": ["A账户", "B账户"],
            "holders": ["乙", "甲"],
            "holders_by_account": {
                "A账户": ["乙", "甲"],
                "B账户": ["乙"],
            },
        }
```

并断言第二条 options SQL 包含 `SELECT DISTINCT 账户, 持有人`。

- [ ] **Step 2: 运行模型和 API 测试确认失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsParams tests/test_tax_reports.py::TestTaxStatisticsApi -q
```

Expected: FAIL；模型忽略/拒绝 holder、options 缺少映射、统计 SQL 缺少持有人条件。

- [ ] **Step 3: 增加 holder 模型字段**

在 `TaxStatisticsParams` 中加入：

```python
    holder: Optional[str] = Field(None, min_length=1, max_length=100)
```

- [ ] **Step 4: 让 options 返回账户—持有人映射**

将原账户查询替换为：

```python
        cursor.execute(
            f"SELECT DISTINCT 账户, 持有人 FROM asset_transactions "
            f"WHERE {base_where} ORDER BY 账户, 持有人"
        )
        option_rows = cursor.fetchall()
        accounts = set()
        holders = set()
        holders_by_account = defaultdict(set)
        for row in option_rows:
            account = str(row.get("账户") or "").strip()
            holder = str(row.get("持有人") or "").strip()
            if account:
                accounts.add(account)
            if holder:
                holders.add(holder)
            if account and holder:
                holders_by_account[account].add(holder)

        sorted_accounts = sorted(accounts)
        options = {
            "years": years,
            "accounts": sorted_accounts,
            "holders": sorted(holders),
            "holders_by_account": {
                account: sorted(holders_by_account.get(account, set()))
                for account in sorted_accounts
            },
        }
```

响应改为：

```python
            "data": options,
```

- [ ] **Step 5: 给统计 SQL 增加参数化持有人条件**

在账户条件后加入：

```python
        if params.holder:
            query += " AND 持有人 = %s"
            query_params.append(params.holder)
```

不拼接 holder 值本身，继续使用 `%s` 参数。

- [ ] **Step 6: 运行模型和 API 测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsParams tests/test_tax_reports.py::TestTaxStatisticsApi -q
```

Expected: 全部通过。

### Task 3: 前端持有人下拉与账户联动

**Files:**
- Modify: `frontend/analytics.html:331-345,2128-2234`
- Test: `tests/test_tax_reports.py:237-315`

- [ ] **Step 1: 写前端结构和联动失败测试**

在 `TestTaxStatisticsFrontend` 增加：

```python
    def test_holder_filter_and_account_linkage_exist(self):
        html = self.html()
        assert 'id="taxHolderSelect"' in html
        assert '>全部持有人</option>' in html
        assert "function populateTaxHolderOptions(account)" in html
        assert "taxOptions.holders_by_account[account] || []" in html
        assert "taxOptions.holders || []" in html
        assert "accountSelect.addEventListener('change'" in html

    def test_holder_is_reset_and_sent_with_statistics_request(self):
        html = self.html()
        assert "document.getElementById('taxHolderSelect').value = '';" in html
        assert "var holder = document.getElementById('taxHolderSelect').value;" in html
        assert "if (holder) body.holder = holder;" in html
```

扩展现有控件测试，加入：

```python
        assert 'id="taxHolderSelect"' in html
```

- [ ] **Step 2: 运行前端静态测试确认失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsFrontend -q
```

Expected: FAIL；当前页面没有 holder select、联动函数和请求字段。

- [ ] **Step 3: 增加持有人控件**

在账户控件后加入：

```html
                    <div class="w-full sm:w-64">
                        <label class="block text-sm font-medium text-gray-700 mb-1">持有人</label>
                        <select id="taxHolderSelect" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary focus:border-transparent text-sm">
                            <option value="">全部持有人</option>
                        </select>
                    </div>
```

- [ ] **Step 4: 扩展 options 状态并实现 DOM 安全联动**

状态改为：

```javascript
        var taxOptions = {
            years: [],
            accounts: [],
            holders: [],
            holders_by_account: {}
        };
```

增加函数：

```javascript
        function populateTaxHolderOptions(account) {
            var holderSelect = document.getElementById('taxHolderSelect');
            var holders = account
                ? (taxOptions.holders_by_account[account] || [])
                : (taxOptions.holders || []);
            holderSelect.innerHTML = '<option value="">全部持有人</option>';
            holders.forEach(function(holder) {
                var holderOption = document.createElement('option');
                holderOption.value = holder;
                holderOption.textContent = holder;
                holderSelect.appendChild(holderOption);
            });
        }
```

在 `initTaxStatisticsTab()` 中绑定账户变化：

```javascript
            document.getElementById('taxAccountSelect').addEventListener('change', function() {
                populateTaxHolderOptions(this.value);
            });
```

options 加载并填充账户后调用：

```javascript
                populateTaxHolderOptions(accountSelect.value);
```

所有动态 holder option 都使用 `value` 和 `textContent`，不拼接不可信属性 HTML。

- [ ] **Step 5: 重置和查询携带 holder**

重置处理器中，在清空账户后加入：

```javascript
                document.getElementById('taxHolderSelect').value = '';
                populateTaxHolderOptions('');
```

构造统计请求体时，在 account 后加入：

```javascript
                var holder = document.getElementById('taxHolderSelect').value;
                if (holder) body.holder = holder;
```

- [ ] **Step 6: 运行前端静态测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsFrontend -q
```

Expected: 全部通过。

### Task 4: 回归验证、构建与部署

**Files:**
- Modify (generated): `frontend/static/css/tailwind.css`
- Verify: all files above

- [ ] **Step 1: 运行全部纳税统计测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py -q
```

Expected: 全部通过；保留并如实报告现有 `Unknown config option: env` 警告。

- [ ] **Step 2: 重建 Tailwind CSS**

Run:

```bash
npm run build:css
```

Expected: 构建成功；可记录但不把 `caniuse-lite` 过期提示当成失败。

- [ ] **Step 3: 检查 Python 和内联 JavaScript**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m py_compile backend/models/schemas.py backend/routes/tax_reports.py backend/main.py
```

Expected: exit 0。

Run:

```bash
~/Projects/household-assets/backend/venv/bin/python -I - <<'PY'
import re
from pathlib import Path
html = Path('frontend/analytics.html').read_text(encoding='utf-8')
scripts = re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>', html, flags=re.S)
Path('/tmp/household-assets-analytics-inline.js').write_text('\n'.join(scripts), encoding='utf-8')
print(f'extracted {len(scripts)} inline scripts')
PY
node --check /tmp/household-assets-analytics-inline.js
```

Expected: 9 个内联脚本，Node exit 0。

- [ ] **Step 4: 检查最终差异**

Run:

```bash
git diff --check
git status --short
```

Expected: 无空白错误；仅现有纳税统计相关文件和文档发生变化。

- [ ] **Step 5: 同步服务器并重启**

Run:

```bash
bash deploy/sync.sh
```

Expected: rsync 包含 `backend/models/schemas.py`、`backend/routes/tax_reports.py`、`frontend/analytics.html` 和生成 CSS（仅实际内容变化的文件会列出）；服务重启后 `/health` 返回数据库正常。

- [ ] **Step 6: 验证公网前端和接口注册**

Run:

```bash
curl -fsS -L "https://www.desertspire.chat/analytics.html?deploy_check=holder_same_day" -o /tmp/household-assets-live-analytics.html
~/Projects/household-assets/backend/venv/bin/python -I - <<'PY'
from pathlib import Path
html = Path('/tmp/household-assets-live-analytics.html').read_text(encoding='utf-8')
print('holder_filter:', 'id="taxHolderSelect"' in html)
print('account_linkage:', 'function populateTaxHolderOptions(account)' in html)
PY
curl -sS -o /tmp/tax-options-response.json -w 'options_status: %{http_code}\n' \
  https://www.desertspire.chat/api/reports/tax-statistics/options
```

Expected:

```text
holder_filter: True
account_linkage: True
options_status: 401
```

401 表示新接口已注册且仍要求 JWT。除非用户另行要求，不提交、不合并、不推送 Git 分支。
