"""Capital flow management endpoints -- CRUD for account_capital_flows table."""

from datetime import date as date_type
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin, get_current_username, get_user_permissions
from models.schemas import CapitalFlowCreate, CapitalFlowUpdate
from routes.holdings_common import get_user_ratios, safe_float

import logging

logger = logging.getLogger(__name__)
router = APIRouter()

TABLE = "account_capital_flows"
ALLOWED_SORT_COLUMNS = frozenset({"日期", "账户", "持有人", "类型", "金额", "币种", "手续费", "汇率", "转出币种", "转入币种", "转出金额", "转入金额"})


def _flow_to_response(row: Dict) -> Dict:
    """Convert DB row to API response, normalizing date and Decimal."""
    result = dict(row)
    for col in ("日期",):
        val = result.get(col)
        if val is not None and hasattr(val, "isoformat"):
            result[col] = val.isoformat()
    for col in ("金额", "手续费"):
        val = result.get(col)
        if val is not None:
            result[col] = float(val)
    for col in ("汇率", "转出金额", "转入金额"):
        val = result.get(col)
        if val is not None:
            result[col] = float(val)
        else:
            result[col] = None
    for col in ("created_at", "updated_at"):
        val = result.get(col)
        if val is not None and hasattr(val, "isoformat"):
            result[col] = val.isoformat()
    return result


# ---------------------- 列表查询 ----------------------

@router.get("/api/admin/capital-flows", summary="列出资金流水")
def list_capital_flows(
    request: Request,
    account: Optional[str] = None,
    holder: Optional[str] = None,
    flow_type: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = 0,
    page_size: int = 20,
    sort_field: Optional[str] = None,
    sort_order: Optional[str] = None,
) -> Dict[str, Any]:
    """List capital flow records with pagination, filtering, and sorting."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        conditions = []
        params = []
        if account:
            conditions.append("账户 = %s")
            params.append(account)
        if holder:
            conditions.append("持有人 = %s")
            params.append(holder)
        if flow_type:
            conditions.append("类型 = %s")
            params.append(flow_type)
        if start_date:
            conditions.append("日期 >= %s")
            params.append(start_date)
        if end_date:
            conditions.append("日期 <= %s")
            params.append(end_date)

        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

        sf = sort_field if sort_field in ALLOWED_SORT_COLUMNS else "日期"
        so = "DESC" if (sort_order or "desc").lower() == "desc" else "ASC"
        order_sql = f"ORDER BY `{sf}` {so}"
        if sf != "日期":
            order_sql += ", 日期 DESC"
        order_sql += ", id DESC"

        page = max(0, page)
        page_size = max(1, min(page_size, 100))
        offset = page * page_size

        count_sql = f"SELECT COUNT(*) AS total FROM {TABLE}" + where
        cursor.execute(count_sql, params)
        total = cursor.fetchone()["total"]

        query_sql = f"SELECT * FROM {TABLE}" + where + " " + order_sql + " LIMIT %s OFFSET %s"
        cursor.execute(query_sql, params + [page_size, offset])
        rows = cursor.fetchall()

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{len(rows)}条记录",
            "data": [_flow_to_response(r) for r in rows],
            "total": total,
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 账户汇总 ----------------------

@router.get("/api/admin/capital-flows/account-summary", summary="获取各账户资金汇总")
def get_account_summary(request: Request) -> Dict[str, Any]:
    """Return total per (account, holder, currency), including currency exchange records.

    Currency exchange: 转出金额 counts as 资金取出 (source currency),
    转入金额 counts as 资金转入 (target currency).
    """
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 1. Regular flows + exchange source side (subtract 转出金额 from source currency)
        cursor.execute(f"""
            SELECT 账户, 持有人, 币种,
                COALESCE(SUM(CASE WHEN 类型 IN ('资金转入','现金收益') THEN 金额 ELSE 0 END), 0) AS 资金转入,
                COALESCE(SUM(CASE WHEN 类型 = '资金取出' THEN 金额 ELSE 0 END), 0) AS 资金取出,
                COALESCE(SUM(CASE WHEN 类型 = '货币兑换' THEN COALESCE(转出金额, 0) ELSE 0 END), 0) AS 兑换转出
            FROM {TABLE}
            GROUP BY 账户, 持有人, 币种
        """)
        rows = cursor.fetchall()

        # 2. Exchange target side (add 转入金额 to target currency)
        cursor.execute(f"""
            SELECT 账户, 持有人, 转入币种 AS 币种,
                COALESCE(SUM(COALESCE(转入金额, 0)), 0) AS 兑换转入
            FROM {TABLE}
            WHERE 类型 = '货币兑换'
            GROUP BY 账户, 持有人, 转入币种
        """)
        exchange_target_rows = cursor.fetchall()

        # Merge into dict keyed by (账户, 持有人, 币种)
        summary_map = {}
        for r in rows:
            key = (r["账户"], r["持有人"], r["币种"])
            summary_map[key] = {
                "资金转入": float(r["资金转入"] or 0),
                "资金取出": float(r["资金取出"] or 0) + float(r["兑换转出"] or 0),
            }
        for r in exchange_target_rows:
            key = (r["账户"], r["持有人"], r["币种"])
            if key not in summary_map:
                summary_map[key] = {"资金转入": 0.0, "资金取出": 0.0}
            summary_map[key]["资金转入"] += float(r["兑换转入"] or 0)

        # Sort by (账户, 持有人, currency priority: 人民币 > 美元 > 港币)
        currency_order = {"人民币": 0, "美元": 1, "港币": 2}
        sorted_keys = sorted(summary_map.keys(), key=lambda k: (
            k[0], k[1], currency_order.get(k[2], 99), k[2]
        ))

        result = []
        for key in sorted_keys:
            v = summary_map[key]
            total = round(v["资金转入"] - v["资金取出"], 2)
            result.append({
                "账户": key[0],
                "持有人": key[1],
                "币种": key[2],
                "资金转入": round(v["资金转入"], 2),
                "资金取出": round(v["资金取出"], 2),
                "总金额": total,
            })

        return {
            "success": True,
            "code": 200,
            "message": "获取账户汇总成功",
            "data": result,
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 单条详情 ----------------------

@router.get("/api/admin/capital-flows/{flow_id}", summary="获取单条资金流水")
def get_capital_flow(flow_id: int, request: Request) -> Dict[str, Any]:
    """Get a single capital flow record by ID."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"SELECT * FROM {TABLE} WHERE id = %s", (flow_id,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="资金流水记录不存在")
        return {
            "success": True,
            "code": 200,
            "message": "获取成功",
            "data": _flow_to_response(row),
        }
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 新增 ----------------------

@router.post("/api/admin/capital-flows", summary="新增资金流水")
def create_capital_flow(data: CapitalFlowCreate, request: Request) -> Dict[str, Any]:
    """Create a new capital flow record."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"INSERT INTO {TABLE} (日期, 账户, 持有人, 类型, 金额, 币种, 手续费, 汇率, 转出币种, 转入币种, 转出金额, 转入金额, 备注) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (data.date, data.account, data.holder, data.flow_type,
             data.amount, data.currency, data.fee, data.exchange_rate,
             data.source_currency, data.target_currency, data.source_amount, data.target_amount,
             data.remark),
        )
        conn.commit()
        new_id = cursor.lastrowid

        logger.info(f"新增资金流水: id={new_id}, {data.account}/{data.holder}, "
                    f"类型={data.flow_type}, 金额={data.amount}")
        return {"success": True, "code": 200, "message": "新增成功", "data": {"id": new_id}}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 更新 ----------------------

@router.put("/api/admin/capital-flows/{flow_id}", summary="更新资金流水")
def update_capital_flow(flow_id: int, data: CapitalFlowUpdate, request: Request) -> Dict[str, Any]:
    """Update an existing capital flow record."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(f"SELECT * FROM {TABLE} WHERE id = %s", (flow_id,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="资金流水记录不存在")

        sets = []
        params = []
        if data.date is not None:
            sets.append("日期 = %s")
            params.append(data.date)
        if data.account is not None:
            sets.append("账户 = %s")
            params.append(data.account)
        if data.holder is not None:
            sets.append("持有人 = %s")
            params.append(data.holder)
        if data.flow_type is not None:
            sets.append("类型 = %s")
            params.append(data.flow_type)
        if data.amount is not None:
            sets.append("金额 = %s")
            params.append(data.amount)
        if data.currency is not None:
            sets.append("币种 = %s")
            params.append(data.currency)
        if data.fee is not None:
            sets.append("手续费 = %s")
            params.append(data.fee)
        if data.exchange_rate is not None:
            sets.append("汇率 = %s")
            params.append(data.exchange_rate)
        if data.source_currency is not None:
            sets.append("转出币种 = %s")
            params.append(data.source_currency)
        if data.target_currency is not None:
            sets.append("转入币种 = %s")
            params.append(data.target_currency)
        if data.source_amount is not None:
            sets.append("转出金额 = %s")
            params.append(data.source_amount)
        if data.target_amount is not None:
            sets.append("转入金额 = %s")
            params.append(data.target_amount)
        if data.remark is not None:
            sets.append("备注 = %s")
            params.append(data.remark)

        if not sets:
            return {"success": True, "code": 200, "message": "无需更新"}

        params.append(flow_id)
        cursor.execute(f"UPDATE {TABLE} SET {', '.join(sets)} WHERE id = %s", params)
        conn.commit()

        logger.info(f"更新资金流水: id={flow_id}")
        return {"success": True, "code": 200, "message": "更新成功"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 删除 ----------------------

@router.delete("/api/admin/capital-flows/{flow_id}", summary="删除资金流水")
def delete_capital_flow(flow_id: int, request: Request) -> Dict[str, Any]:
    """Delete a capital flow record."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(f"SELECT id FROM {TABLE} WHERE id = %s", (flow_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="资金流水记录不存在")

        cursor.execute(f"DELETE FROM {TABLE} WHERE id = %s", (flow_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="资金流水记录不存在")
        conn.commit()

        logger.info(f"删除资金流水: id={flow_id}")
        return {"success": True, "code": 200, "message": "删除成功"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 筛选选项 ----------------------

@router.get("/api/admin/capital-flows/options", summary="获取资金流水筛选选项")
def get_capital_flow_options(request: Request) -> Dict[str, Any]:
    """Return distinct accounts and holders for filter dropdowns."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(f"SELECT DISTINCT 账户 FROM {TABLE} ORDER BY 账户")
        accounts = [r["账户"] for r in cursor.fetchall()]

        cursor.execute(f"SELECT DISTINCT 持有人 FROM {TABLE} ORDER BY 持有人")
        holders = [r["持有人"] for r in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "message": "获取筛选选项成功",
            "data": {"accounts": accounts, "holders": holders},
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 资产账户选项（从 asset_accounts 表）-----------------------

@router.get("/api/admin/asset-accounts/options", summary="获取资产账户选项")
def get_asset_account_options(request: Request) -> Dict[str, Any]:
    """Return account-holder pairs from asset_accounts where is_active=1."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT 账户, 持有人 FROM asset_accounts WHERE is_active = 1 ORDER BY 账户, 持有人"
        )
        rows = cursor.fetchall()

        return {
            "success": True,
            "code": 200,
            "message": "获取资产账户选项成功",
            "data": [{"账户": r["账户"], "持有人": r["持有人"]} for r in rows],
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 现金余额（非管理员也可用）-----------------------

@router.get("/api/capital-flows/balance", summary="获取现金余额")
def get_cash_balance(date: Optional[str] = None, request: Request = None) -> Dict[str, Any]:
    """Return cash balance per (account, holder, currency) up to the given date.

    Balance = capital_flows SUM + trade_flows from asset_transactions.
    Currency exchange records are properly accounted:
      - 转出金额 is deducted from source currency
      - 转入金额 is added to target currency
    If date is provided, only flows up to (inclusive) that date are counted.
    User account ratios from user_account_bindings are applied to scale balances.
    """
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 获取用户账户比例（管理员不限制，无需缩放）
        is_admin = perms.get("type") == "all"
        ratio_date = date if date else date_type.today().isoformat()
        user_ratios = {} if is_admin else get_user_ratios(conn, username, ratio_date)

        date_filter = ""
        date_params = []
        exchange_date_filter = ""
        if date:
            date_filter = " WHERE 日期 <= %s"
            exchange_date_filter = " AND 日期 <= %s"
            date_params = [date]

        # 1. Capital flows: regular types + exchange source side (subtract 转出金额)
        cursor.execute(f"""
            SELECT 账户, 持有人, 币种,
                COALESCE(SUM(CASE
                    WHEN 类型 IN ('资金转入','现金收益')
                        THEN (金额 - COALESCE(手续费, 0))
                    WHEN 类型 = '资金取出'
                        THEN -(金额 + COALESCE(手续费, 0))
                    WHEN 类型 = '货币兑换'
                        THEN -COALESCE(转出金额, 0)
                    ELSE 0 END), 0) AS cf_balance
            FROM {TABLE}
            {date_filter}
            GROUP BY 账户, 持有人, 币种
        """, date_params)
        cf_rows = cursor.fetchall()

        # 2. Currency exchange target side (add 转入金额 to target currency)
        cursor.execute(f"""
            SELECT 账户, 持有人, 转入币种 AS 币种,
                COALESCE(SUM(COALESCE(转入金额, 0)), 0) AS cf_balance
            FROM {TABLE}
            WHERE 类型 = '货币兑换'{exchange_date_filter}
            GROUP BY 账户, 持有人, 转入币种
        """, date_params)
        exchange_target_rows = cursor.fetchall()

        # Merge CF results into a dict keyed by (账户, 持有人, 币种)
        cf_map = {}
        for r in cf_rows:
            key = f"{r['账户']}|{r['持有人']}|{r['币种']}"
            cf_map[key] = float(r["cf_balance"] or 0)
        for r in exchange_target_rows:
            key = f"{r['账户']}|{r['持有人']}|{r['币种']}"
            cf_map[key] = cf_map.get(key, 0.0) + float(r["cf_balance"] or 0)

        # 3. Trade balances by currency
        trade_date_filter = " WHERE 日期 <= %s" if date else ""
        cursor.execute(f"""
            SELECT 账户, 持有人, 币种,
                COALESCE(SUM(CASE WHEN 操作 = '卖出' THEN 金额 ELSE 0 END), 0) +
                COALESCE(SUM(CASE WHEN 操作 = '现金分红' THEN 金额 ELSE 0 END), 0) -
                COALESCE(SUM(CASE WHEN 操作 = '买入' THEN 金额 ELSE 0 END), 0) -
                COALESCE(SUM(COALESCE(手续费, 0)), 0) AS trade_balance
            FROM asset_transactions
            {trade_date_filter}
            GROUP BY 账户, 持有人, 币种
        """, date_params)
        trade_rows = cursor.fetchall()
        trade_map = {}
        for r in trade_rows:
            key = f"{r['账户']}|{r['持有人']}|{r['币种']}"
            trade_map[key] = float(r["trade_balance"] or 0)

        # 4. Merge CF + trade, apply user ratios and permission filter
        all_keys = set(cf_map.keys()) | set(trade_map.keys())
        result = []
        for key in sorted(all_keys):
            account, holder, currency = key.split("|", 2)
            raw_balance = cf_map.get(key, 0.0) + trade_map.get(key, 0.0)
            # 非管理员用户：仅返回有绑定的账户，并乘以持有比例
            if not is_admin:
                ratio_key = f"{account}|{holder}"
                if not user_ratios:
                    continue  # 无任何绑定记录，不返回任何账户
                coeff = user_ratios.get(ratio_key)
                if coeff is None:
                    continue  # 该账户不在用户绑定范围内，跳过
                balance = round(raw_balance * coeff, 2)
            else:
                balance = round(raw_balance, 2)
            result.append({
                "账户": account,
                "持有人": holder,
                "币种": currency,
                "现金余额": balance,
            })

        return {
            "success": True,
            "code": 200,
            "message": "获取现金余额成功",
            "data": result,
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
