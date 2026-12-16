"""AI 自然语言问答端点 — 将用户问题转为 SQL 查询并返回智能回答。"""

import os
import re
import json
import logging
import traceback
from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from db.connection import get_db_connection
from auth.jwt import get_current_username, get_user_permissions
from routes.holdings_common import get_user_ratios

logger = logging.getLogger(__name__)
router = APIRouter()

# ---------------------- 请求模型 ----------------------

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500, description="用户的自然语言问题")
    history: list[dict] = Field(default_factory=list, max_length=20, description="对话历史 [{role, content}]")


# ---------------------- 数据库 Schema 描述（注入给 LLM） ----------------------

DB_SCHEMA = """
你是一个投资数据库查询助手。根据用户的自然语言问题，生成一条只读 MySQL SELECT 语句。

## 数据库表结构

### daily_asset_snapshots_rmb（人民币计价日资产快照 — 最常用）
列名（中文）：
- 日期 (DATE) — 快照日期
- 账户 (VARCHAR) — 券商/银行账户名
- 持有人 (VARCHAR) — 资产持有人姓名
- 代码 (VARCHAR) — 资产代码（股票/基金代码）
- 名称 (VARCHAR) — 资产名称
- 投资类型 (VARCHAR) — 值为"配置"（长期持有）或"交易"（主动买卖），股票/基金属于"交易"
- 投资子类型 (VARCHAR) — 实际值仅: NULL、"普通交易"、"新股中签"、"配置"。股票查询用"普通交易"，不要用"股票"
- 币种 (VARCHAR) — 如"人民币"、"美元"、"港元"
- 数量 (DECIMAL) — 持有份额/股数
- 清仓次数 (INT) — 该资产被清仓的次数
- 年化收益率 (DECIMAL) — 年化收益率（小数，如0.15表示15%）
- 累计收益(人民币) (DECIMAL) — 累计收益金额（人民币）
- 日收益(人民币) (DECIMAL) — 当日收益金额（人民币）
- 计算金额(人民币) (DECIMAL) — 持仓市值（人民币）
- 净值(人民币) (DECIMAL) — 单位净值（人民币）
- 计算净值(人民币) (DECIMAL) — 经计算调整后的单位净值（人民币）

### daily_asset_snapshots（本币计价日资产快照）
- 日期, 账户, 持有人, 代码, 名称
- 投资类型, 投资子类型, 币种
- 数量, 清仓次数
- 年化收益率(本币) (DECIMAL) — 年化收益率（本币）
- 累计收益(本币) (DECIMAL) — 累计收益金额（本币）
- 日收益(本币) (DECIMAL) — 当日收益金额（本币）
- 计算金额(本币) (DECIMAL) — 持仓市值（本币）
- 净值 (DECIMAL) — 单位净值（本币）
- 计算净值 (DECIMAL) — 经计算调整后的单位净值（本币）

### asset_transactions（交易记录）
- id (INT) — 主键
- 日期 (DATE) — 交易日期
- 账户 (VARCHAR), 持有人 (VARCHAR), 代码 (VARCHAR), 名称 (VARCHAR)
- 操作 (VARCHAR) — "买入"、"卖出"、"红利再投"、"现金分红"
- 金额 (DECIMAL) — 交易金额
- 数量 (DECIMAL) — 交易数量（份额/股数）
- 价格 (DECIMAL) — 交易价格
- 手续费 (DECIMAL)
- 持仓数量 (DECIMAL) — 交易后剩余持仓数量
- 清仓次数 (INT) — 到该笔交易为止的清仓次数
- 投资类型 (VARCHAR) — "配置"或"交易"
- 投资子类型 (VARCHAR)
- 币种 (VARCHAR)
- 备注 (VARCHAR)

### asset_codes（资产代码映射）
- 代码, 名称, TS代码, TS类别, AK代码, AK类别
- 资产大类, 资产小类, 资产细分, 资产地区, 资产形态
- 净值类别, 资产市场, 币种

### net_value（净值表）
- 日期, 账户, 持有人, 净值, 累计净值

### trade_date（交易日）
- 日期, A股(TINYINT), 港股(TINYINT), 美股(TINYINT)

## 查询模板（必须严格遵循）

### 通用规则
1. 只生成 SELECT，禁止 INSERT/UPDATE/DELETE/DROP 等写操作
2. 只返回 SQL 语句本身，不要任何解释、注释、markdown
3. 默认 LIMIT 20（除非用户指定数量）
4. 列名含括号或中文时必须用反引号包裹，如 `累计收益(人民币)`
5. 字符串值用单引号

### 模板1：最赚钱/收益最高的资产
用户问"最赚钱的股票/基金/资产"时，生成以下SQL：
SELECT `代码`, `名称`, SUM(`日收益(人民币)`) AS 总收益, SUM(`计算金额(人民币)`) AS 总市值
FROM daily_asset_snapshots_rmb
WHERE `投资类型` = '交易'
GROUP BY `代码`, `名称`
ORDER BY 总收益 DESC
LIMIT 10

如果用户指定了"今天/最近/当天"等时间限定，加 WHERE `日期` = (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)

### 模板2：最近交易记录
SELECT `日期`, `代码`, `名称`, `操作`, `金额`, `数量`, `价格`
FROM asset_transactions
ORDER BY `日期` DESC
LIMIT 20

### 模板3：持仓占比分析
SELECT `代码`, `名称`, SUM(`计算金额(人民币)`) AS 总市值,
       ROUND(SUM(`计算金额(人民币)`) / (SELECT SUM(`计算金额(人民币)`) FROM daily_asset_snapshots_rmb WHERE `日期` = (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)) * 100, 2) AS 占比
FROM daily_asset_snapshots_rmb
WHERE `日期` = (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)
GROUP BY `代码`, `名称`
ORDER BY 总市值 DESC
LIMIT 10

### 模板4：日收益/每日行情
用户问"今天收益/某日收益"时：
SELECT `代码`, `名称`, SUM(`日收益(人民币)`) AS 总日收益
FROM daily_asset_snapshots_rmb
WHERE `日期` = (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)
GROUP BY `代码`, `名称`
ORDER BY 总日收益 DESC
LIMIT 20

### 模板5：特定代码/名称搜索
SELECT * FROM daily_asset_snapshots_rmb
WHERE `日期` = (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)
  AND (`代码` LIKE '%关键词%' OR `名称` LIKE '%关键词%')
LIMIT 20

### 模板6：累计收益/累计盈亏（用户问"累计赚了多少/累计收益/累计盈亏"）
累计收益通过汇总所有历史日收益来计算（与收益查询页面口径一致，使用 SUM(`日收益(人民币)`)）：
SELECT `代码`, `名称`, SUM(`日收益(人民币)`) AS 累计收益
FROM daily_asset_snapshots_rmb
WHERE `日期` <= (SELECT MAX(`日期`) FROM daily_asset_snapshots_rmb)
GROUP BY `代码`, `名称`
ORDER BY 累计收益 DESC
LIMIT 20

如果用户指定了账户/持有人，筛选时必须使用 `(账户, 持有人) IN (('账户名', '持有人名'))` 格式（与数据权限过滤格式一致），例如：
  AND (账户, 持有人) IN (('富途证券', '胡向方'))
如果只查某个账户/持有人的汇总（不按资产明细），用 GROUP BY `账户`, `持有人`。
注意：WHERE 条件用 `日期 <= (SELECT MAX(日期)...)` 而非 `日期 = ...`，因为要累加所有历史日收益。

### 模板7：无匹配模板时
根据问题自由生成SQL，但务必注意：
- 查询"收益排名/最赚钱"时用 SUM(`日收益(人民币)`) 聚合，可跨日期
- 查询"累计收益/累计盈亏"时用 SUM(`日收益(人民币)`) 且限定 `日期 <= (SELECT MAX(日期) FROM daily_asset_snapshots_rmb)`
- `累计收益(人民币)` 列不要直接使用（该列包含后台调整值与日收益汇总不一致），始终用 SUM(`日收益(人民币)`) 来衡量收益
- 只查 daily_asset_snapshots_rmb（除非涉及交易记录用asset_transactions）
- 聚合时 GROUP BY `代码`,`名称`
"""

ANSWER_PROMPT = """根据用户问题和以下查询结果，用中文简要回答。金额单位为"元"，请自行转换为万元或亿元（1万=10000元，1亿=100000000元）。只列出前5名即可。用纯文字不要用表格。结果为空就说没有数据。"""


# ---------------------- Anthropic API 调用 ----------------------

def _get_anthropic_client():
    """延迟导入 Anthropic 客户端，避免模块加载时的依赖问题。"""
    from anthropic import Anthropic
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY 环境变量未设置")
    base_url = os.environ.get("ANTHROPIC_BASE_URL")
    kwargs = {"api_key": api_key}
    if base_url:
        kwargs["base_url"] = base_url
    return Anthropic(**kwargs)


def _call_claude(system_prompt: str, user_message: str, max_tokens: int = 1000, history: list[dict] | None = None) -> str:
    """调用 Claude API，返回文本响应。

    history 为对话历史列表 [{role, content}]，会以原生多轮 messages 传入 Claude，
    使模型能理解上下文中的指代和追问。最多取最近 10 条。
    """
    client = _get_anthropic_client()
    model = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")

    try:
        # 禁用 thinking，避免第三方模型返回 ThinkingBlock 导致解析失败
        extra_kwargs = {}
        if os.environ.get("ANTHROPIC_DISABLE_THINKING", "1") == "1":
            extra_kwargs["thinking"] = {"type": "disabled"}

        # 构建 messages 数组：历史消息 + 当前用户消息
        messages = []
        if history:
            # 限制最近 10 条历史消息（5 轮 Q&A），防止 prompt 过长
            recent = history[-10:]
            for msg in recent:
                role = msg.get("role", "")
                content = msg.get("content", "")
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": user_message})

        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=messages,
            **extra_kwargs,
        )
        # 兼容多种 content block 类型：优先取 TextBlock，回退到 ThinkingBlock
        for block in response.content:
            if hasattr(block, "text") and block.text:
                return block.text.strip()
            if hasattr(block, "thinking") and block.thinking:
                return block.thinking.strip()
        # 无有效文本内容
        logger.warning(f"Claude 响应无 TextBlock，content: {response.content}")
        raise HTTPException(status_code=500, detail="AI 返回了空的响应内容")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Claude API 调用失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"AI 服务调用失败: {str(e)[:100]}")


# ---------------------- SQL 安全校验 ----------------------

# 禁止的 SQL 关键词（不区分大小写）
FORBIDDEN_PATTERNS = [
    r'\bINSERT\b', r'\bUPDATE\b', r'\bDELETE\b', r'\bDROP\b',
    r'\bALTER\b', r'\bCREATE\b', r'\bTRUNCATE\b', r'\bRENAME\b',
    r'\bREPLACE\b', r'\bGRANT\b', r'\bREVOKE\b', r'\bEXEC\b',
    r'\bEXECUTE\b', r'\bCALL\b', r'\bLOAD\b', r'\bINTO\s+(OUTFILE|DUMPFILE)\b',
    r'\bSLEEP\b', r'\bBENCHMARK\b',
]


def _validate_sql(sql: str) -> str:
    """校验 SQL 是否为安全的只读查询。返回清洗后的 SQL。"""
    sql_stripped = sql.strip().rstrip(";")

    # 去掉可能的 markdown 代码块标记
    sql_stripped = re.sub(r'^```(?:sql)?\s*', '', sql_stripped)
    sql_stripped = re.sub(r'\s*```$', '', sql_stripped)

    # 检查是否以 SELECT 开头（允许 WITH/EXPLAIN）
    if not re.match(r'^\s*(SELECT|WITH|EXPLAIN)\b', sql_stripped, re.IGNORECASE):
        raise HTTPException(status_code=400, detail=f"AI 生成的语句不是 SELECT 查询，已拒绝: {sql_stripped[:80]}")

    # 检查是否包含禁止的关键词
    for pattern in FORBIDDEN_PATTERNS:
        if re.search(pattern, sql_stripped, re.IGNORECASE):
            raise HTTPException(status_code=400, detail=f"SQL 包含禁止操作: {pattern}")

    return sql_stripped


# ---------------------- 用户数据访问过滤 ----------------------

# 需要用持有比例系数乘算的金额列关键词
_MONETARY_COLUMN_KEYWORDS = [
    '收益', '金额', '市值', '净值', '价格', '手续费',
    'income', 'profit', 'amount', 'value', 'price', 'fee', 'nav',
]


def _apply_ratios_to_rows(rows: list, user_ratios: dict) -> list:
    """对查询结果中的金额字段乘以用户持有比例系数。

    仅当 user_ratios 中存在非 1.0 的系数时才执行修改。
    金额列通过列名关键词匹配（收益/金额/市值等）。
    """
    if not user_ratios or not rows:
        return rows

    # 全部系数为 1.0 时跳过
    if all(abs(c - 1.0) < 0.0001 for c in user_ratios.values()):
        return rows

    for row in rows:
        account = str(row.get('账户', '') or '')
        holder = str(row.get('持有人', '') or '')
        coeff = 1.0

        if account and holder:
            coeff = user_ratios.get(f"{account}|{holder}", 1.0)
        elif len(user_ratios) == 1:
            coeff = list(user_ratios.values())[0]

        if abs(coeff - 1.0) < 0.0001:
            continue

        for col in list(row.keys()):
            col_lower = str(col).lower()
            if any(kw in col_lower for kw in _MONETARY_COLUMN_KEYWORDS):
                val = row[col]
                if isinstance(val, (int, float)) and val is not None:
                    row[col] = round(val * coeff, 2)

    return rows


def _build_ratio_filter_literal(user_ratios: dict) -> str:
    """构建字面量形式的 (账户, 持有人) IN (...) 过滤条件，用于注入 prompt。"""
    if not user_ratios:
        return "AND 1=0"
    pairs = []
    for key in user_ratios:
        account, holder = key.split("|", 1)
        # 防止 SQL 注入：账户和持有人不应包含单引号，但做安全转义
        safe_account = account.replace("'", "''")
        safe_holder = holder.replace("'", "''")
        pairs.append(f"('{safe_account}', '{safe_holder}')")
    return f"AND (账户, 持有人) IN ({', '.join(pairs)})"


# 涉及 账户/持有人 列的数据表（需要权限过滤）
_PROTECTED_TABLES = [
    "daily_asset_snapshots_rmb",
    "daily_asset_snapshots",
    "asset_transactions",
    "net_value",
]


def _build_schema_with_filters(user_ratios: dict) -> str:
    """为普通用户构建带数据访问限制的 schema prompt。

    admin 用户不调用此函数，直接使用原始 DB_SCHEMA。
    """
    # 构建账户-持有人列表（含持有比例）
    pair_lines = []
    for key, coeff in user_ratios.items():
        account, holder = key.split("|", 1)
        pct = f"{coeff * 100:.0f}%" if coeff != 1.0 else ""
        line = f"  - 账户: '{account}', 持有人: '{holder}'"
        if pct:
            line += f"，持有比例: {pct}"
        pair_lines.append(line)

    filter_clause = _build_ratio_filter_literal(user_ratios)

    restriction = f"""## ⚠️ 数据访问限制（最高优先级，必须严格遵守！）

当前用户仅被授权访问以下账户-持有人组合的数据（含持有比例，系统会自动对金额字段乘算比例）：
{chr(10).join(pair_lines)}

**所有查询以下表的 SQL 必须在 WHERE 子句中包含此精确过滤条件：**
- daily_asset_snapshots_rmb
- daily_asset_snapshots
- asset_transactions
- net_value

过滤条件（直接复制到 WHERE 子句中）：
```sql
{filter_clause}
```

违反此规则的 SQL 将被拒绝执行。即使问题看似需要查询全部数据，也必须加上此过滤条件。
"""
    return restriction + "\n\n" + DB_SCHEMA


def _validate_user_access(sql: str, user_ratios: dict) -> None:
    """安全网：校验 AI 生成的 SQL 是否包含用户数据访问过滤。

    仅检查涉及受保护表的查询；不涉及这些表的查询（如纯 asset_codes 查询）放行。
    """
    if not user_ratios:
        raise HTTPException(status_code=400, detail="用户未绑定任何账户数据")

    sql_upper = sql.upper()

    # 检查 SQL 是否涉及受保护的表
    touches_protected = any(
        table.upper() in sql_upper
        for table in _PROTECTED_TABLES
    )

    if not touches_protected:
        # 不涉及需保护的表（如只查 asset_codes），放行
        return

    # 检查是否包含 (账户, 持有人) IN (...) 过滤
    if "(账户, 持有人)" not in sql and "( 账户, 持有人 )" not in sql:
        raise HTTPException(
            status_code=400,
            detail="AI 生成的 SQL 缺少数据权限过滤条件，请重新提问。"
        )

    # 进一步校验：提取 IN 子句中的账户-持有人对，逐一校验是否在授权范围内
    match = re.search(
        r'\(\s*账户\s*,\s*持有人\s*\)\s+IN\s*\((.+?)\)',
        sql, re.IGNORECASE | re.DOTALL
    )
    if match:
        in_content = match.group(1)
        pairs_in_sql = re.findall(
            r"\(\s*'([^']*)'\s*,\s*'([^']*)'\s*\)",
            in_content
        )
        for acct, holder in pairs_in_sql:
            key = f"{acct}|{holder}"
            if key not in user_ratios:
                raise HTTPException(
                    status_code=400,
                    detail=f"AI 生成的 SQL 包含未授权的账户-持有人对：{acct}-{holder}"
                )
    # 如果 IN 子句中没有匹配到任何对（可能是 AI 用了不同的引号格式），
    # 不在此处拒绝，因为前面的 (账户, 持有人) 模式检查已经通过

    # 通过校验
    return


# ---------------------- 主端点 ----------------------

@router.post("/api/ask")
async def ask_question(request: Request, body: AskRequest):
    """AI 自然语言问答 — 将问题转为 SQL 查询并返回智能回答。"""
    username = get_current_username(request)
    permissions = get_user_permissions(username)
    is_admin = permissions.get("type") == "all"
    question = body.question.strip()

    logger.info(f"[ask] 用户 {username} (admin={is_admin}) 提问: {question}")

    # --- 步骤0: 非管理员获取账户绑定 ---
    user_ratios = {}
    if not is_admin:
        bind_conn = None
        try:
            bind_conn = get_db_connection()
            user_ratios = get_user_ratios(bind_conn, username, str(date.today()))
        finally:
            if bind_conn:
                try:
                    bind_conn.close()
                except Exception:
                    pass

        if not user_ratios:
            return {
                "success": True,
                "code": 200,
                "message": "查询完成",
                "data": {
                    "question": question,
                    "answer": "您的账户尚未绑定任何持仓数据，请联系管理员进行账户绑定。",
                    "sql": "",
                    "rows": [],
                    "row_count": 0,
                }
            }

    # --- 步骤1: 自然语言 → SQL ---
    # admin 使用原始 DB_SCHEMA，普通用户注入数据访问过滤
    schema = DB_SCHEMA if is_admin else _build_schema_with_filters(user_ratios)
    sql_prompt = f"用户问题：{question}\n\n请生成 SQL 查询："

    try:
        raw_sql = _call_claude(schema, sql_prompt, max_tokens=800, history=body.history)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成 SQL 失败: {str(e)}")
        raise HTTPException(status_code=500, detail="AI 生成 SQL 失败，请稍后重试")

    logger.info(f"[ask] 生成的 SQL: {raw_sql}")

    # --- 步骤2: 安全校验 ---
    safe_sql = _validate_sql(raw_sql)
    # 非管理员额外校验：确保 SQL 包含数据访问过滤
    if not is_admin:
        _validate_user_access(safe_sql, user_ratios)

    # --- 步骤3: 执行查询 ---
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(safe_sql)
        rows = cursor.fetchall()

        # 转换 Decimal/date 等类型为可 JSON 序列化的格式
        from decimal import Decimal
        from datetime import datetime

        def serialize_value(val):
            if val is None:
                return None
            if isinstance(val, Decimal):
                return float(val)
            if isinstance(val, (date, datetime)):
                return str(val)
            return val

        rows_serialized = [
            {k: serialize_value(v) for k, v in row.items()}
            for row in rows
        ]

        # 非管理员：对金额字段乘以持有比例系数（与收益查询页面口径一致）
        if not is_admin:
            rows_serialized = _apply_ratios_to_rows(rows_serialized, user_ratios)

        logger.info(f"[ask] 查询返回 {len(rows_serialized)} 行")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"SQL 执行失败: {str(e)}\nSQL: {safe_sql}")
        raise HTTPException(status_code=400, detail=f"查询执行失败: {str(e)[:150]}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

    # --- 步骤4: 结果 → 自然语言回答 ---
    if len(rows_serialized) == 0:
        answer = "未找到符合条件的数据，请尝试调整问题或确认数据是否存在。"
    else:
        # 如果结果较少，直接传给 AI 润色；较多时截断
        results_for_ai = rows_serialized
        if len(rows_serialized) > 20:
            results_for_ai = rows_serialized[:20]
            truncation_note = f"\n（结果共{len(rows_serialized)}行，仅展示前20行）"
        else:
            truncation_note = ""

        results_json = json.dumps(results_for_ai, ensure_ascii=False, indent=2)
        answer_prompt = (
            f"用户问题：{question}\n\n"
            f"查询结果：{results_json}{truncation_note}\n\n"
            f"请用简洁的中文回答用户的问题。"
        )

        try:
            answer = _call_claude(ANSWER_PROMPT, answer_prompt, max_tokens=600, history=body.history)
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"生成回答失败: {str(e)}")
            # 回答生成失败不阻塞，返回原始数据
            answer = f"查询到 {len(rows_serialized)} 条结果，请查看数据表格了解详情。"

    return {
        "success": True,
        "code": 200,
        "message": "查询完成",
        "data": {
            "question": question,
            "answer": answer,
            "sql": safe_sql,
            "rows": rows_serialized,
            "row_count": len(rows_serialized),
        }
    }
