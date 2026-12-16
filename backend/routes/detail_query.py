"""Detail query endpoints — historical snapshot filtering with pagination."""

from datetime import date as date_type
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import get_current_username, get_user_permissions
from routes.holdings_common import (
    get_user_ratios,
    apply_ratios_to_records,
    build_ratio_where,
    safe_float,
    get_table_name,
    normalize_field_names,
)
from models.schemas import DetailFilterParams

import logging

logger = logging.getLogger(__name__)
router = APIRouter()

DETAIL_FILTER_COLUMNS = {
    "account": "账户",
    "holder": "持有人",
    "portfolioType": "投资类型",
    "portfolioSubtype": "投资子类型",
    "code": "代码",
}

DETAIL_OPTION_FIELDS = {
    "accounts": ("account", "账户"),
    "holders": ("holder", "持有人"),
    "portfolio_types": ("portfolioType", "投资类型"),
    "portfolio_subtypes": ("portfolioSubtype", "投资子类型"),
    "codes": ("code", "代码"),
    "names": ("name", "名称"),
}


def build_detail_filter_where(params: DetailFilterParams, skip_field: Optional[str] = None) -> tuple:
    where_parts = []
    query_params = []

    # 日期范围筛选
    if params.start_date:
        where_parts.append(" AND 日期 >= %s")
        query_params.append(params.start_date)
    if params.end_date:
        where_parts.append(" AND 日期 <= %s")
        query_params.append(params.end_date)

    # 关键词搜索优先：模糊匹配代码和名称
    if params.keyword:
        kw = f"%{params.keyword}%"
        where_parts.append(" AND (代码 LIKE %s OR 名称 LIKE %s)")
        query_params.extend([kw, kw])
    else:
        for field_name, column_name in DETAIL_FILTER_COLUMNS.items():
            if field_name == skip_field:
                continue
            value = getattr(params, field_name)
            if value:
                where_parts.append(f" AND {column_name} = %s")
                query_params.append(value)

        if skip_field != "name" and params.name:
            where_parts.append(" AND 名称 LIKE %s")
            query_params.append(f"%{params.name}%")

    return "".join(where_parts), query_params


def get_detail_distinct_values(
    cursor,
    table_name: str,
    params: DetailFilterParams,
    response_key: str,
    column_name: str,
    perm_where: str = "",
    perm_params: Optional[list] = None,
) -> list:
    param_name = DETAIL_OPTION_FIELDS[response_key][0]
    filter_where, filter_params = build_detail_filter_where(params, skip_field=param_name)
    query = (
        f"SELECT DISTINCT {column_name} FROM {table_name} "
        f"WHERE {column_name} IS NOT NULL" + filter_where + perm_where + f" ORDER BY {column_name}"
    )
    cursor.execute(query, tuple(filter_params) + tuple(perm_params or []))
    return [row[column_name] for row in cursor.fetchall()]


def get_detail_code_name_map(
    cursor,
    table_name: str,
    params: DetailFilterParams,
    perm_where: str = "",
    perm_params: Optional[list] = None,
) -> list:
    filter_where, filter_params = build_detail_filter_where(params)
    query = (
        f"SELECT DISTINCT 代码, 名称 FROM {table_name} "
        "WHERE 代码 IS NOT NULL AND 名称 IS NOT NULL" + filter_where + perm_where + " ORDER BY 代码"
    )
    cursor.execute(query, tuple(filter_params) + tuple(perm_params or []))
    return [{"code": row["代码"], "name": row["名称"]} for row in cursor.fetchall()]


DETAIL_SORT_COLUMNS = {
    "日期": {"daily_asset_snapshots_rmb": "日期", "daily_asset_snapshots": "日期"},
    "账户": {"daily_asset_snapshots_rmb": "账户", "daily_asset_snapshots": "账户"},
    "持有人": {"daily_asset_snapshots_rmb": "持有人", "daily_asset_snapshots": "持有人"},
    "代码": {"daily_asset_snapshots_rmb": "代码", "daily_asset_snapshots": "代码"},
    "名称": {"daily_asset_snapshots_rmb": "名称", "daily_asset_snapshots": "名称"},
    "投资类型": {"daily_asset_snapshots_rmb": "投资类型", "daily_asset_snapshots": "投资类型"},
    "投资子类型": {"daily_asset_snapshots_rmb": "投资子类型", "daily_asset_snapshots": "投资子类型"},
    "清仓次数": {"daily_asset_snapshots_rmb": "清仓次数", "daily_asset_snapshots": "清仓次数"},
    "年化收益率": {"daily_asset_snapshots_rmb": "年化收益率", "daily_asset_snapshots": "年化收益率(本币)"},
    "累计收益": {"daily_asset_snapshots_rmb": "累计收益(人民币)", "daily_asset_snapshots": "累计收益(本币)"},
    "日收益": {"daily_asset_snapshots_rmb": "日收益(人民币)", "daily_asset_snapshots": "日收益(本币)"},
    "计算金额": {"daily_asset_snapshots_rmb": "计算金额(人民币)", "daily_asset_snapshots": "计算金额(本币)"},
    "数量": {"daily_asset_snapshots_rmb": "数量", "daily_asset_snapshots": "数量"},
    "净值": {"daily_asset_snapshots_rmb": "净值(人民币)", "daily_asset_snapshots": "净值"},
    "计算净值": {"daily_asset_snapshots_rmb": "计算净值(人民币)", "daily_asset_snapshots": "计算净值"},
    "币种": {"daily_asset_snapshots_rmb": "币种", "daily_asset_snapshots": "币种"},
}

DETAIL_AGGREGATE_COLUMNS = {
    "daily_asset_snapshots_rmb": {
        "amount": "计算金额(人民币)",
        "return": "累计收益(人民币)",
        "daily_profit": "日收益(人民币)",
    },
    "daily_asset_snapshots": {
        "amount": "计算金额(本币)",
        "return": "累计收益(本币)",
        "daily_profit": "日收益(本币)",
    },
}


def quote_identifier(identifier: str) -> str:
    return f"`{identifier.replace('`', '``')}`"


def get_detail_order_clause(params: DetailFilterParams, table_name: str) -> str:
    table_columns = DETAIL_SORT_COLUMNS.get(params.sortField)
    if not table_columns or table_name not in table_columns:
        raise HTTPException(status_code=400, detail=f"不支持的排序字段：{params.sortField}")

    direction = params.sortDirection.upper()
    column_name = table_columns[table_name]
    return f" ORDER BY {quote_identifier(column_name)} {direction}"


def empty_detail_statistics() -> dict:
    return {
        "total_records": 0,
        "total_amount": 0,
        "holding_profit": 0,
        "daily_profit_sum": 0,
        "daily_return_rate": 0.0,
        "currency_stats": {},
    }


def build_detail_statistics(total_row: Optional[dict], currency_stats: Optional[dict] = None) -> dict:
    total_records = int(safe_float(total_row.get("total_records") if total_row else 0))
    total_amount = safe_float(total_row.get("total_amount") if total_row else 0)
    holding_profit = safe_float(total_row.get("holding_profit") if total_row else 0)
    daily_profit_sum = safe_float(total_row.get("daily_profit_sum") if total_row else 0)

    daily_return_rate = 0.0
    if total_amount and (total_amount - daily_profit_sum) != 0:
        daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

    return {
        "total_records": total_records,
        "total_amount": round(total_amount, 0),
        "holding_profit": round(holding_profit, 0),
        "daily_profit_sum": round(daily_profit_sum, 0),
        "daily_return_rate": round(daily_return_rate, 2),
        "currency_stats": currency_stats or {},
    }


def get_detail_statistics(cursor, table_name: str, where_sql: str, params: tuple) -> dict:
    columns = DETAIL_AGGREGATE_COLUMNS[table_name]
    query = (
        "SELECT COUNT(*) AS total_records, "
        f"COALESCE(SUM({quote_identifier(columns['amount'])}), 0) AS total_amount, "
        f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS holding_profit, "
        f"COALESCE(SUM({quote_identifier(columns['daily_profit'])}), 0) AS daily_profit_sum "
        f"FROM {table_name} WHERE 1=1" + where_sql
    )
    cursor.execute(query, params)
    total_row = cursor.fetchone() or {}

    currency_stats = {}
    if table_name == "daily_asset_snapshots":
        grouped_query = (
            "SELECT 币种, "
            f"COALESCE(SUM({quote_identifier(columns['amount'])}), 0) AS total_amount, "
            f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS holding_profit, "
            f"COALESCE(SUM({quote_identifier(columns['daily_profit'])}), 0) AS daily_profit_sum "
            f"FROM {table_name} WHERE 1=1" + where_sql + " GROUP BY 币种"
        )
        cursor.execute(grouped_query, params)
        for row in cursor.fetchall():
            stats = build_detail_statistics({
                "total_records": 0,
                "total_amount": row.get("total_amount"),
                "holding_profit": row.get("holding_profit"),
                "daily_profit_sum": row.get("daily_profit_sum"),
            })
            currency_stats[row.get("币种", "未知")] = {
                "total_amount": stats["total_amount"],
                "daily_profit": stats["daily_profit_sum"],
                "holding_profit": stats["holding_profit"],
                "daily_return_rate": stats["daily_return_rate"],
            }

    return build_detail_statistics(total_row, currency_stats)


def calculate_detail_statistics(data: list, table_name: str) -> dict:
    """计算明细查询统计项（旧实现，保留用于兼容性）。"""
    total_records = len(data)
    total_amount = sum(safe_float(item.get("计算金额")) for item in data)
    holding_profit = sum(safe_float(item.get("累计收益")) for item in data)
    daily_profit_sum = sum(safe_float(item.get("日收益")) for item in data)

    daily_return_rate = 0.0
    if total_amount and (total_amount - daily_profit_sum) != 0:
        daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

    currency_stats = {}
    if table_name == "daily_asset_snapshots":
        from collections import defaultdict
        grouped = defaultdict(lambda: {"total_amount": 0.0, "daily_profit": 0.0, "holding_profit": 0.0})
        for item in data:
            currency = item.get("币种", "未知")
            grouped[currency]["total_amount"] += safe_float(item.get("计算金额"))
            grouped[currency]["daily_profit"] += safe_float(item.get("日收益"))
            grouped[currency]["holding_profit"] += safe_float(item.get("累计收益"))

        for currency, values in grouped.items():
            c_total = values["total_amount"]
            c_daily = values["daily_profit"]
            c_rate = 0.0
            if c_total and (c_total - c_daily) != 0:
                c_rate = (c_daily / (c_total - c_daily)) * 100
            currency_stats[currency] = {
                "total_amount": round(values["total_amount"], 0),
                "daily_profit": round(values["daily_profit"], 0),
                "holding_profit": round(values["holding_profit"], 0),
                "daily_return_rate": round(c_rate, 2),
            }

    return {
        "total_records": total_records,
        "total_amount": round(total_amount, 0),
        "holding_profit": round(holding_profit, 0),
        "daily_profit_sum": round(daily_profit_sum, 0),
        "daily_return_rate": round(daily_return_rate, 2),
        "currency_stats": currency_stats,
    }


@router.post("/api/detail-filter-options", summary="明细查询筛选候选项",
             description="根据明细筛选条件返回历史快照候选项")
def get_detail_filter_options(params: DetailFilterParams, request: Request) -> Dict[str, Any]:
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        table_name = get_table_name(params.currency)

        perms = get_user_permissions(username)
        is_admin = perms.get("type") == "all"
        ratio_where, ratio_params = "", []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date_type.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        result = {}
        for response_key, (_, column_name) in DETAIL_OPTION_FIELDS.items():
            result[response_key] = get_detail_distinct_values(
                cursor, table_name, params, response_key, column_name, ratio_where, ratio_params
            )
        result["code_name_map"] = get_detail_code_name_map(cursor, table_name, params, ratio_where, ratio_params)

        return {
            "success": True,
            "code": 200,
            "message": "明细筛选候选项获取成功",
            "data": result,
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/detail-data", summary="历史快照明细查询",
             description="根据筛选条件分页查询历史快照明细数据，返回当前页数据和全量统计")
def get_detail_data(params: DetailFilterParams, request: Request) -> Dict[str, Any]:
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(params.currency)
        today = date_type.today().isoformat()
        user_ratios = get_user_ratios(conn, username, today)
        filter_where, query_params = build_detail_filter_where(params)
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params = []
        if not is_admin:
            if user_ratios:
                placeholders = []
                for key in user_ratios:
                    account, holder = key.split("|", 1)
                    placeholders.append("(%s, %s)")
                    ratio_params.extend([account, holder])
                ratio_where = f" AND (账户, 持有人) IN ({', '.join(placeholders)})"
            else:
                ratio_where = " AND 1=0"
        where_sql = filter_where + ratio_where
        all_params = tuple(query_params) + tuple(ratio_params)
        order_clause = get_detail_order_clause(params, table_name)

        statistics = get_detail_statistics(cursor, table_name, where_sql, all_params)
        offset = (params.page - 1) * params.pageSize
        query = f"SELECT * FROM {table_name} WHERE 1=1" + where_sql + order_clause + " LIMIT %s OFFSET %s"

        cursor.execute(query, all_params + (params.pageSize, offset))
        data = cursor.fetchall()
        data = normalize_field_names(data, table_name)
        data = [
            {k: v for k, v in item.items() if k != '代码'}
            for item in data
        ]
        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

        if user_ratios:
            data = apply_ratios_to_records(data, user_ratios)
        if user_ratios:
            scaled_total_amount = sum(safe_float(item.get("计算金额")) for item in data)
            scaled_holding_profit = sum(safe_float(item.get("累计收益")) for item in data)
            scaled_daily_profit = sum(safe_float(item.get("日收益")) for item in data)
            scaled_daily_return_rate = 0.0
            if scaled_total_amount and (scaled_total_amount - scaled_daily_profit) != 0:
                scaled_daily_return_rate = (scaled_daily_profit / (scaled_total_amount - scaled_daily_profit)) * 100
            statistics["total_amount"] = round(scaled_total_amount, 0)
            statistics["holding_profit"] = round(scaled_holding_profit, 0)
            statistics["daily_profit_sum"] = round(scaled_daily_profit, 0)
            statistics["daily_return_rate"] = round(scaled_daily_return_rate, 2)

        total_records = statistics["total_records"]
        total_pages = (total_records + params.pageSize - 1) // params.pageSize if total_records else 0
        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{total_records}条记录",
            "data": data,
            "statistics": statistics,
            "pagination": {
                "page": params.page,
                "pageSize": params.pageSize,
                "totalRecords": total_records,
                "totalPages": total_pages,
            },
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
