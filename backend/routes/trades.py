"""Trade record management endpoints — CRUD for asset_transactions table."""

TRADE_TABLE = "asset_transactions"

# 允许排序的列名白名单（防 SQL 注入）
ALLOWED_SORT_COLUMNS = frozenset({
    "日期", "账户", "持有人", "代码", "名称", "操作",
    "数量", "价格", "金额", "手续费", "投资类型", "投资子类型", "币种"
})

from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin
from models.schemas import TradeRecordCreate, TradeRecordUpdate, TradeRecordFilter

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


def unique_sorted_values(rows: list, field_name: str) -> list:
    return sorted({row[field_name] for row in rows if row.get(field_name)})


def unique_code_name_map(rows: list) -> list:
    pairs = sorted({(row["代码"], row["名称"]) for row in rows if row.get("代码") and row.get("名称")})
    return [{"code": code, "name": name} for code, name in pairs]


def empty_trade_page(message: str = "查询成功") -> Dict[str, Any]:
    return {
        "success": True,
        "code": 200,
        "message": message,
        "data": [],
        "total": 0,
    }


def build_order_clause(sort_field: Optional[str], sort_order: Optional[str], table_alias: str = "") -> str:
    """构建安全的 ORDER BY 子句，仅允许白名单列名。始终追加 日期 DESC, id DESC 确保排序稳定"""
    field = sort_field if sort_field in ALLOWED_SORT_COLUMNS else "日期"
    order = "DESC" if (sort_order or "desc").lower() == "desc" else "ASC"
    prefix = f"{table_alias}." if table_alias else ""
    parts = [f"{prefix}`{field}` {order}"]
    if field != "日期":
        parts.append(f"{prefix}日期 DESC")
    parts.append(f"{prefix}id DESC")
    return "ORDER BY " + ", ".join(parts)


def build_account_holder_where(combinations: list) -> tuple[str, list]:
    clauses = []
    params = []
    for item in combinations:
        account = item.get("账户")
        holder = item.get("持有人")
        if not account or not holder:
            continue
        clauses.append("(账户 = %s AND 持有人 = %s)")
        params.extend([account, holder])
    return " OR ".join(clauses), params


def recalculate_positions(conn, account: str, holder: str, code: str) -> None:
    """重新计算指定(账户, 持有人, 代码)组合的持仓数量和清仓次数。

    按日期升序遍历该组合的所有交易记录，逐日计算累计持仓。
    当持仓归零时清仓次数+1，并回溯更新当日及之前清仓次数为0的记录。
    """
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        f"SELECT id, 日期, 操作, 数量 FROM {TRADE_TABLE} "
        "WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s "
        "ORDER BY 日期 ASC, id ASC",
        (account, holder, code)
    )
    rows = cursor.fetchall()
    cursor.close()
    if not rows:
        return

    from collections import defaultdict

    daily_ops: dict[str, dict[str, float]] = defaultdict(
        lambda: {"买入": 0.0, "卖出": 0.0, "红利再投": 0.0}
    )
    day_row_ids: dict[str, list[int]] = defaultdict(list)

    for row in rows:
        date_str = row["日期"].strftime("%Y-%m-%d") if hasattr(row["日期"], "strftime") else str(row["日期"])[:10]
        op = row["操作"] or ""
        qty = float(row["数量"] or 0)
        daily_ops[date_str][op] = daily_ops[date_str].get(op, 0.0) + qty
        day_row_ids[date_str].append(row["id"])

    update_cursor = conn.cursor()

    # 先将该组合所有记录的清仓次数重置为0，然后重新计算
    # 防止之前错误的数据修改导致清仓次数残留（如卖出改买入后不会自动修正）
    update_cursor.execute(
        f"UPDATE {TRADE_TABLE} SET 清仓次数 = 0 "
        "WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s",
        (account, holder, code)
    )

    total_position = 0.0
    total_clearance = 0

    for date_str in sorted(daily_ops.keys()):
        ops = daily_ops[date_str]
        daily_buy = ops.get("买入", 0.0)
        daily_sell = ops.get("卖出", 0.0)
        daily_dividend = ops.get("红利再投", 0.0)

        daily_net = daily_buy + daily_dividend - daily_sell
        position_after = total_position + daily_net

        if position_after < 0.0001:
            position_after = 0.0
        else:
            position_after = max(0.0, position_after)

        # 更新当天每条记录的持仓数量
        for row_id in day_row_ids[date_str]:
            update_cursor.execute(
                f"UPDATE {TRADE_TABLE} SET 持仓数量 = %s WHERE id = %s",
                (position_after, row_id)
            )

        total_position = position_after

        if total_position == 0.0:
            total_clearance += 1
            # 更新当天所有记录的清仓次数
            for row_id in day_row_ids[date_str]:
                update_cursor.execute(
                    f"UPDATE {TRADE_TABLE} SET 清仓次数 = %s WHERE id = %s",
                    (total_clearance, row_id)
                )
            # 回溯更新：日期<=当天 且 清仓次数=0 的记录
            update_cursor.execute(
                f"UPDATE {TRADE_TABLE} SET 清仓次数 = %s "
                "WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s "
                "AND 日期 <= %s AND 清仓次数 = 0",
                (total_clearance, account, holder, code, date_str)
            )

    update_cursor.close()


def recalculate_for_record(conn, account: str, holder: str, code: str) -> None:
    """CRUD 操作后重新计算受影响的 (账户, 持有人, 代码) 组合。"""
    recalculate_positions(conn, account, holder, code)
    # 清理下游快照表，使受影响的组合在下次同步时重新生成
    cursor = conn.cursor()
    for table in ("daily_asset_snapshots", "daily_asset_snapshots_rmb"):
        cursor.execute(
            f"DELETE FROM {table} WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s",
            (account, holder, code)
        )
    cursor.close()


def validate_sell_quantity(conn, account: str, holder: str, code: str,
                           operation: str, quantity: float,
                           exclude_trade_id: int = None) -> None:
    """校验卖出数量不超过当前净持仓数量。

    计算该组合(账户/持有人/代码)的累计买入+红利再投 - 累计卖出，
    已完全清仓的轮次净值为0不影响结果。
    """
    if operation not in ("卖出",):
        return

    cursor = conn.cursor(dictionary=True)

    if exclude_trade_id:
        cursor.execute(
            f"SELECT 操作, 数量 FROM {TRADE_TABLE} "
            "WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s AND id != %s",
            (account, holder, code, exclude_trade_id)
        )
    else:
        cursor.execute(
            f"SELECT 操作, 数量 FROM {TRADE_TABLE} "
            "WHERE 账户 = %s AND 持有人 = %s AND 代码 = %s",
            (account, holder, code)
        )
    rows = cursor.fetchall()
    cursor.close()

    if not rows:
        raise HTTPException(
            status_code=400,
            detail=f"该组合({account}/{holder}/{code})没有任何买入记录，无法执行卖出操作"
        )

    # 累计净持仓 = 买入+红利再投 - 卖出（已清仓轮次净值为0，不影响当前轮次判断）
    current_position = 0.0
    for row in rows:
        op = row["操作"] or ""
        qty = float(row["数量"] or 0)
        if op in ("买入", "红利再投"):
            current_position += qty
        elif op == "卖出":
            current_position -= qty

    current_position = max(0.0, current_position)

    if quantity > current_position:
        raise HTTPException(
            status_code=400,
            detail=f"卖出数量({quantity:.4f})超过当前持仓({current_position:.4f})，"
                   f"账户={account}，持有人={holder}，代码={code}"
        )


@router.get("/api/admin/trade-options", summary="获取交易筛选选项",
            description="获取交易记录筛选所需的账户、持有人、代码、名称和资产代码映射")
def get_trade_options(request: Request) -> Dict[str, Any]:
    """获取交易记录筛选选项"""
    require_admin(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT DISTINCT 账户, 持有人, 代码, 名称
               FROM daily_asset_snapshots_rmb
               WHERE 清仓次数 = 0
                 AND 账户 IS NOT NULL
                 AND 持有人 IS NOT NULL
                 AND 代码 IS NOT NULL
                 AND 名称 IS NOT NULL
               ORDER BY 账户, 持有人, 代码, 名称"""
        )
        snapshot_rows = cursor.fetchall()

        cursor.execute("SELECT 代码, 名称, 币种 FROM asset_codes ORDER BY 代码")
        asset_codes = cursor.fetchall()

        return {
            "success": True,
            "code": 200,
            "message": "获取交易筛选选项成功",
            "data": {
                "accounts": unique_sorted_values(snapshot_rows, "账户"),
                "holders": unique_sorted_values(snapshot_rows, "持有人"),
                "codes": unique_sorted_values(snapshot_rows, "代码"),
                "names": unique_sorted_values(snapshot_rows, "名称"),
                "code_name_map": unique_code_name_map(snapshot_rows),
                "asset_codes": asset_codes,
            }
        }
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# ---------------------- Trade Records ----------------------

@router.post("/api/admin/trades", summary="查询交易记录",
             description="根据条件筛选交易记录，支持分页")
def list_trades(filter_data: TradeRecordFilter, request: Request) -> Dict[str, Any]:
    """查询交易记录列表"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = f"SELECT * FROM {TRADE_TABLE} WHERE 1=1"
        params = []

        if filter_data.account:
            query += " AND 账户 = %s"
            params.append(filter_data.account)
        if filter_data.holder:
            query += " AND 持有人 = %s"
            params.append(filter_data.holder)
        if filter_data.keyword:
            kw = f"%{filter_data.keyword}%"
            query += " AND (代码 LIKE %s OR 名称 LIKE %s)"
            params.extend([kw, kw])
        else:
            if filter_data.code:
                query += " AND 代码 = %s"
                params.append(filter_data.code)
            if filter_data.name:
                query += " AND 名称 = %s"
                params.append(filter_data.name)
        if filter_data.start_date:
            query += " AND 日期 >= %s"
            params.append(filter_data.start_date)
        if filter_data.end_date:
            query += " AND 日期 <= %s"
            params.append(filter_data.end_date)
        if filter_data.operation:
            query += " AND 操作 = %s"
            params.append(filter_data.operation)

        query += " " + build_order_clause(filter_data.sort_field, filter_data.sort_order)

        if filter_data.limit:
            query += " LIMIT %s"
            params.append(filter_data.limit)
            if filter_data.offset:
                query += " OFFSET %s"
                params.append(filter_data.offset)
        else:
            query += " LIMIT 200"

        cursor.execute(query, params)
        trades = cursor.fetchall()

        # 获取总数
        count_query = f"SELECT COUNT(*) as total FROM {TRADE_TABLE} WHERE 1=1"
        count_params = []
        if filter_data.account:
            count_query += " AND 账户 = %s"
            count_params.append(filter_data.account)
        if filter_data.holder:
            count_query += " AND 持有人 = %s"
            count_params.append(filter_data.holder)
        if filter_data.keyword:
            kw = f"%{filter_data.keyword}%"
            count_query += " AND (代码 LIKE %s OR 名称 LIKE %s)"
            count_params.extend([kw, kw])
        else:
            if filter_data.code:
                count_query += " AND 代码 = %s"
                count_params.append(filter_data.code)
            if filter_data.name:
                count_query += " AND 名称 = %s"
                count_params.append(filter_data.name)
        if filter_data.start_date:
            count_query += " AND 日期 >= %s"
            count_params.append(filter_data.start_date)
        if filter_data.end_date:
            count_query += " AND 日期 <= %s"
            count_params.append(filter_data.end_date)
        if filter_data.operation:
            count_query += " AND 操作 = %s"
            count_params.append(filter_data.operation)

        cursor.execute(count_query, count_params)
        total = cursor.fetchone()["total"]

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{len(trades)}条记录",
            "data": trades,
            "total": total
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/trades-default", summary="查询默认交易记录",
             description="根据最近共同交易日的账户持有人组合查询各组合最新交易记录")
def list_default_trades(filter_data: TradeRecordFilter, request: Request) -> Dict[str, Any]:
    """查询默认交易记录列表"""
    require_admin(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """SELECT 日期
               FROM market_calendar
               WHERE 共同交易日 = 1
               ORDER BY ABS(DATEDIFF(日期, CURDATE())) ASC
               LIMIT 1"""
        )
        common_date_row = cursor.fetchone()
        if not common_date_row:
            return empty_trade_page("未找到共同交易日")

        common_date = common_date_row["日期"]
        cursor.execute(
            """SELECT DISTINCT 账户, 持有人
               FROM daily_asset_snapshots_rmb
               WHERE 日期 = %s
                 AND 账户 IS NOT NULL
                 AND 持有人 IS NOT NULL
               ORDER BY 账户, 持有人""",
            (common_date,)
        )
        combinations = cursor.fetchall()

        where_clause, where_params = build_account_holder_where(combinations)
        if not where_clause:
            return empty_trade_page("最近共同交易日没有账户持有人组合")

        latest_subquery = f"""
            SELECT 账户, 持有人, MAX(日期) AS max_date
            FROM {TRADE_TABLE}
            WHERE {where_clause}
            GROUP BY 账户, 持有人
        """

        limit = filter_data.limit or 20
        offset = filter_data.offset or 0

        list_query = f"""
            SELECT t.*
            FROM {TRADE_TABLE} t
            INNER JOIN ({latest_subquery}) latest
              ON t.账户 = latest.账户
             AND t.持有人 = latest.持有人
             AND t.日期 = latest.max_date
            {build_order_clause(filter_data.sort_field, filter_data.sort_order, 't')}
            LIMIT %s OFFSET %s
        """
        cursor.execute(list_query, where_params + [limit, offset])
        trades = cursor.fetchall()

        count_query = f"""
            SELECT COUNT(*) AS total
            FROM {TRADE_TABLE} t
            INNER JOIN ({latest_subquery}) latest
              ON t.账户 = latest.账户
             AND t.持有人 = latest.持有人
             AND t.日期 = latest.max_date
        """
        cursor.execute(count_query, where_params)
        total = cursor.fetchone()["total"]

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{len(trades)}条记录",
            "data": trades,
            "total": total,
        }
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@router.get("/api/admin/trades/{trade_id}", summary="获取单条交易记录",
            description="根据ID获取交易记录详情")
def get_trade(trade_id: int, request: Request) -> Dict[str, Any]:
    """获取单条交易记录"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"SELECT * FROM {TRADE_TABLE} WHERE id = %s", (trade_id,))
        trade = cursor.fetchone()
        if not trade:
            raise HTTPException(status_code=404, detail="交易记录不存在")
        return {
            "success": True,
            "code": 200,
            "message": "获取交易记录成功",
            "data": trade
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/trades/check-duplicate", summary="检查交易记录重复",
             description="检查是否存在相同账户、持有人、日期、代码、操作、数量、价格的交易记录")
def check_duplicate_trade(trade_data: TradeRecordCreate, request: Request) -> Dict[str, Any]:
    """检查重复交易记录"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        quantity_clause = "数量 IS NULL" if trade_data.quantity is None else "数量 = %s"
        price_clause = "价格 IS NULL" if trade_data.price is None else "价格 = %s"
        params = [trade_data.account, trade_data.holder, trade_data.date, trade_data.code,
                  trade_data.operation]
        if trade_data.quantity is not None:
            params.append(trade_data.quantity)
        if trade_data.price is not None:
            params.append(trade_data.price)

        cursor.execute(
            f"""SELECT id, 账户, 持有人, 日期, 代码, 名称, 操作, 数量, 价格, 金额, 币种,
                        投资类型, 投资子类型, 备注
                 FROM {TRADE_TABLE}
                 WHERE 账户 = %s AND 持有人 = %s AND 日期 = %s AND 代码 = %s
                   AND 操作 = %s AND {quantity_clause} AND {price_clause}""",
            params
        )
        duplicates = cursor.fetchall()

        return {
            "success": True,
            "code": 200,
            "message": f"找到 {len(duplicates)} 条重复记录" if duplicates else "未找到重复记录",
            "data": {"duplicates": duplicates, "count": len(duplicates)}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/trades/create", summary="新增交易记录",
             description="新增一条交易记录，名称和币种自动从asset_codes获取")
def create_trade(trade_data: TradeRecordCreate, request: Request) -> Dict[str, Any]:
    """新增交易记录"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 从asset_codes获取名称和币种
        cursor.execute("SELECT 名称, 币种 FROM asset_codes WHERE 代码 = %s", (trade_data.code,))
        asset = cursor.fetchone()
        if not asset:
            raise HTTPException(status_code=400, detail=f"代码 {trade_data.code} 在asset_codes表中不存在")

        name = asset["名称"]
        currency = asset["币种"]

        # 金额处理: 现金分红使用传入金额，数量和价格置0
        if trade_data.operation == "现金分红":
            trade_data.quantity = 0
            trade_data.price = 0
        else:
            computed_amount = (trade_data.quantity or 0) * (trade_data.price or 0)
            if abs(computed_amount - trade_data.amount) > 0.01:
                logger.warning(f"金额不一致: 传入{trade_data.amount}, 计算{computed_amount}, 使用计算值")
                trade_data.amount = computed_amount

        # 卖出数量校验：不能超过当前清仓次数下的持仓数量
        validate_sell_quantity(conn, trade_data.account, trade_data.holder, trade_data.code,
                               trade_data.operation, trade_data.quantity or 0)

        cursor.execute(
            f"""INSERT INTO {TRADE_TABLE}
               (账户, 持有人, 代码, 名称, 日期, 操作, 清仓次数, 持仓数量, 金额, 数量, 价格, 手续费,
                投资类型, 投资子类型, 币种, 备注)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (trade_data.account, trade_data.holder, trade_data.code, name,
             trade_data.date, trade_data.operation, 0, trade_data.quantity or 0,
             trade_data.amount, trade_data.quantity, trade_data.price, trade_data.fee,
             trade_data.portfolio_type, trade_data.portfolio_subtype,
             currency, trade_data.remark or '')
        )
        conn.commit()
        new_id = cursor.lastrowid

        # 现金分红同步到资金流水表
        if trade_data.operation == "现金分红":
            cursor.execute(
                """INSERT INTO account_capital_flows
                   (日期, 账户, 持有人, 类型, 金额, 币种, 手续费, 汇率, 备注)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (trade_data.date, trade_data.account, trade_data.holder,
                 "现金收益", trade_data.amount, currency, trade_data.fee or 0,
                 None, f"交易记录#{new_id} 现金分红")
            )
            logger.info(f"同步现金分红到资金流水: trade_id={new_id}, "
                        f"{trade_data.account}/{trade_data.holder}, 金额={trade_data.amount}")

        recalculate_for_record(conn, trade_data.account, trade_data.holder, trade_data.code)
        conn.commit()

        logger.info(f"新增交易记录成功: id={new_id}, 代码={trade_data.code}")
        return {
            "success": True,
            "code": 200,
            "message": "交易记录新增成功",
            "data": {"id": new_id}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.put("/api/admin/trades/{trade_id}", summary="更新交易记录",
            description="更新交易记录，名称和币种自动从asset_codes获取")
def update_trade(trade_id: int, trade_data: TradeRecordUpdate, request: Request) -> Dict[str, Any]:
    """更新交易记录"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 获取旧记录信息（用于后续重算和现金分红同步）
        cursor.execute(
            f"SELECT 账户, 持有人, 代码, 操作, 金额, 日期, 数量 FROM {TRADE_TABLE} WHERE id = %s", (trade_id,)
        )
        old_row = cursor.fetchone()
        if not old_row:
            raise HTTPException(status_code=404, detail="交易记录不存在")
        old_account = old_row["账户"]
        old_holder = old_row["持有人"]
        old_code = old_row["代码"]
        old_operation = old_row["操作"]
        old_amount = old_row["金额"]
        old_date = old_row["日期"]
        old_quantity = old_row["数量"]

        # 获取更新字段
        update_fields = []
        params = []

        if trade_data.account is not None:
            update_fields.append("账户 = %s")
            params.append(trade_data.account)
        if trade_data.holder is not None:
            update_fields.append("持有人 = %s")
            params.append(trade_data.holder)

        # 如果代码变更，重新获取名称和币种
        if trade_data.code is not None:
            cursor.execute("SELECT 名称, 币种 FROM asset_codes WHERE 代码 = %s", (trade_data.code,))
            asset = cursor.fetchone()
            if not asset:
                raise HTTPException(status_code=400, detail=f"代码 {trade_data.code} 在asset_codes表中不存在")
            update_fields.append("代码 = %s")
            params.append(trade_data.code)
            update_fields.append("名称 = %s")
            params.append(asset["名称"])
            update_fields.append("币种 = %s")
            params.append(asset["币种"])

        if trade_data.date is not None:
            update_fields.append("日期 = %s")
            params.append(trade_data.date)
        if trade_data.operation is not None:
            update_fields.append("操作 = %s")
            params.append(trade_data.operation)
        if trade_data.quantity is not None:
            update_fields.append("数量 = %s")
            params.append(trade_data.quantity)
            update_fields.append("持仓数量 = %s")
            params.append(trade_data.quantity)
        if trade_data.price is not None:
            update_fields.append("价格 = %s")
            params.append(trade_data.price)
        if trade_data.fee is not None:
            update_fields.append("手续费 = %s")
            params.append(trade_data.fee)
        if trade_data.portfolio_type is not None:
            update_fields.append("投资类型 = %s")
            params.append(trade_data.portfolio_type)
        if trade_data.portfolio_subtype is not None:
            update_fields.append("投资子类型 = %s")
            params.append(trade_data.portfolio_subtype)
        if trade_data.remark is not None:
            update_fields.append("备注 = %s")
            params.append(trade_data.remark)

        # 金额处理: 现金分红使用传入金额；如果数量和价格都有则重新计算金额
        if trade_data.operation == "现金分红":
            update_fields.append("数量 = %s")
            params.append(0)
            update_fields.append("价格 = %s")
            params.append(0)
            update_fields.append("持仓数量 = %s")
            params.append(0)
            if trade_data.amount is not None:
                update_fields.append("金额 = %s")
                params.append(trade_data.amount)
        elif trade_data.quantity is not None and trade_data.price is not None:
            computed_amount = trade_data.quantity * trade_data.price
            if trade_data.amount is not None and abs(computed_amount - trade_data.amount) > 0.01:
                logger.warning(f"金额不一致: 传入{trade_data.amount}, 计算{computed_amount}, 使用计算值")
            update_fields.append("金额 = %s")
            params.append(computed_amount)
        elif trade_data.amount is not None:
            update_fields.append("金额 = %s")
            params.append(trade_data.amount)

        if not update_fields:
            raise HTTPException(status_code=400, detail="没有提供任何更新字段")

        # 卖出数量校验：不能超过当前清仓次数下的持仓数量
        effective_operation = trade_data.operation if trade_data.operation is not None else old_operation
        effective_quantity = trade_data.quantity if trade_data.quantity is not None else (float(old_quantity or 0))
        effective_account = trade_data.account if trade_data.account is not None else old_account
        effective_holder = trade_data.holder if trade_data.holder is not None else old_holder
        effective_code = trade_data.code if trade_data.code is not None else old_code
        validate_sell_quantity(conn, effective_account, effective_holder, effective_code,
                               effective_operation, effective_quantity, exclude_trade_id=trade_id)

        params.append(trade_id)
        query = f"UPDATE {TRADE_TABLE} SET {', '.join(update_fields)} WHERE id = %s"
        cursor.execute(query, params)

        # 确定更新后的字段值
        new_operation = trade_data.operation if trade_data.operation is not None else old_operation
        new_account = trade_data.account if trade_data.account is not None else old_account
        new_holder = trade_data.holder if trade_data.holder is not None else old_holder
        new_code = trade_data.code if trade_data.code is not None else old_code

        # 现金分红同步到资金流水表
        new_amount = trade_data.amount if trade_data.amount is not None else old_amount
        new_date = trade_data.date if trade_data.date is not None else old_date

        if old_operation == "现金分红":
            cursor.execute(
                "DELETE FROM account_capital_flows WHERE 备注 = %s",
                (f"交易记录#{trade_id} 现金分红",)
            )
            logger.info(f"移除旧的现金分红同步: trade_id={trade_id}")

        if new_operation == "现金分红":
            # 获取币种
            trade_currency = None
            if trade_data.code is not None:
                cursor.execute("SELECT 币种 FROM asset_codes WHERE 代码 = %s", (trade_data.code,))
                code_row = cursor.fetchone()
                trade_currency = code_row["币种"] if code_row else "人民币"
            else:
                # 币种未变化，从旧记录获取
                cursor.execute(
                    f"SELECT 币种 FROM {TRADE_TABLE} WHERE id = %s", (trade_id,)
                )
                trade_row = cursor.fetchone()
                trade_currency = trade_row["币种"] if trade_row else "人民币"

            # 获取更新后的日期
            if trade_data.date is None:
                cursor.execute(
                    f"SELECT 日期 FROM {TRADE_TABLE} WHERE id = %s", (trade_id,)
                )
                date_row = cursor.fetchone()
                new_date = date_row["日期"] if date_row else new_date

            cursor.execute(
                """INSERT INTO account_capital_flows
                   (日期, 账户, 持有人, 类型, 金额, 币种, 手续费, 汇率, 备注)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (new_date, new_account, new_holder,
                 "现金收益", new_amount, trade_currency, trade_data.fee if trade_data.fee is not None else 0,
                 None, f"交易记录#{trade_id} 现金分红")
            )
            logger.info(f"同步现金分红到资金流水: trade_id={trade_id}, "
                        f"{new_account}/{new_holder}, 金额={new_amount}")

        conn.commit()

        recalculate_for_record(conn, new_account, new_holder, new_code)
        if (new_account != old_account or new_holder != old_holder or new_code != old_code):
            recalculate_for_record(conn, old_account, old_holder, old_code)
        conn.commit()

        logger.info(f"更新交易记录成功: id={trade_id}")
        return {
            "success": True,
            "code": 200,
            "message": "交易记录更新成功"
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/trades/{trade_id}", summary="删除交易记录",
               description="删除指定ID的交易记录")
def delete_trade(trade_id: int, request: Request) -> Dict[str, Any]:
    """删除交易记录"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 获取记录信息（用于后续重算和现金分红同步）
        cursor.execute(
            f"SELECT 账户, 持有人, 代码, 操作 FROM {TRADE_TABLE} WHERE id = %s", (trade_id,)
        )
        old_row = cursor.fetchone()
        if not old_row:
            raise HTTPException(status_code=404, detail="交易记录不存在")
        old_account = old_row["账户"]
        old_holder = old_row["持有人"]
        old_code = old_row["代码"]
        old_operation = old_row["操作"]

        cursor.execute(f"DELETE FROM {TRADE_TABLE} WHERE id = %s", (trade_id,))

        # 现金分红同步：删除对应的资金流水记录
        if old_operation == "现金分红":
            cursor.execute(
                "DELETE FROM account_capital_flows WHERE 备注 = %s",
                (f"交易记录#{trade_id} 现金分红",)
            )
            logger.info(f"删除现金分红同步: trade_id={trade_id}")

        conn.commit()

        recalculate_for_record(conn, old_account, old_holder, old_code)
        conn.commit()

        logger.info(f"删除交易记录成功: id={trade_id}")
        return {
            "success": True,
            "code": 200,
            "message": "交易记录删除成功"
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
