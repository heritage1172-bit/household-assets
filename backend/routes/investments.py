"""Investment data endpoints — queries, filters, statistics, charts."""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import (
    get_current_username,
    get_user_permissions,
    build_permission_where,
    get_effective_combinations,
    apply_coefficient_to_record,
)
from routes.auth import map_external_role
from models.schemas import DateParam, FilterParams, DetailFilterParams, AccountParam, DateRangeParam

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


def safe_float(value, default=0.0):
    """安全转换值为浮点数，失败时返回默认值"""
    try:
        return float(value or default)
    except (ValueError, TypeError):
        return default


def validate_date_format(date_str: str) -> bool:
    """验证日期格式是否为 YYYY-MM-DD"""
    from datetime import datetime
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def get_table_name(currency: Optional[str]) -> str:
    """根据币种选择返回对应的数据表名"""
    table_map = {
        '人民币': 'daily_asset_snapshots_rmb',
        '本币': 'daily_asset_snapshots'
    }
    return table_map.get(currency, 'daily_asset_snapshots')


def normalize_detail_currency(currency: Optional[str]) -> str:
    """明细查询仅允许历史快照表，缺省使用人民币快照。"""
    normalized_currency = (currency or '').strip()
    if not normalized_currency:
        return '人民币'
    if normalized_currency not in ('人民币', '本币'):
        raise HTTPException(status_code=400, detail=f"不支持的币种：{currency}")
    return normalized_currency


def normalize_field_names(data: list, table_name: str) -> list:
    """
    将不同数据表的字段名统一映射为标准字段名

    daily_asset_snapshots_rmb (人民币表) -> 标准字段名
    daily_asset_snapshots (本币表) -> 标准字段名
    """
    if not data:
        return data

    # 定义字段映射关系
    # 格式: {'目标标准字段名': ['可能的源字段名1', '可能的源字段名2', ...]}
    field_mappings = {
        '计算金额': ['计算金额(人民币)', '计算金额(本币)'],
        '累计收益': ['累计收益(人民币)', '累计收益(本币)'],
        '日收益': ['日收益(人民币)', '日收益(本币)'],
        '年化收益率': ['年化收益率', '年化收益率(本币)'],  # RMB表用的是标准名
        '净值': ['净值(人民币)', '净值'],
        '计算净值': ['计算净值(人民币)', '计算净值'],
    }

    # 获取源数据的第一个样本，分析字段名
    sample = data[0]
    source_fields = set(sample.keys())

    # 构建从源字段到标准字段的反向映射
    # 只映射实际存在于数据中的字段
    source_to_standard = {}
    for standard_field, possible_sources in field_mappings.items():
        for source_field in possible_sources:
            if source_field in source_fields:
                source_to_standard[source_field] = standard_field
                break

    # 如果没有需要映射的字段，直接返回原数据
    if not source_to_standard:
        return data

    # 转换数据：将源字段名替换为标准字段名
    normalized_data = []
    for row in data:
        new_row = {}
        for key, value in row.items():
            # 如果该字段需要映射，使用标准字段名；否则保留原字段名
            new_key = source_to_standard.get(key, key)
            new_row[new_key] = value
        normalized_data.append(new_row)

    return normalized_data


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
    """构建明细查询筛选 WHERE 片段，所有用户输入均参数化。"""
    where_parts = []
    query_params = []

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
    params: DetailFilterParams,
    response_key: str,
    column_name: str,
    perm_where: str = "",
    perm_params: Optional[list] = None,
) -> list:
    """查询明细筛选候选项，跳过当前候选字段自身以支持联动。"""
    param_name = DETAIL_OPTION_FIELDS[response_key][0]
    filter_where, filter_params = build_detail_filter_where(params, skip_field=param_name)
    query = (
        f"SELECT DISTINCT {column_name} FROM daily_asset_snapshots_rmb "
        f"WHERE {column_name} IS NOT NULL" + filter_where + perm_where + f" ORDER BY {column_name}"
    )
    cursor.execute(query, tuple(filter_params) + tuple(perm_params or []))
    return [row[column_name] for row in cursor.fetchall()]


def get_detail_code_name_map(
    cursor,
    params: DetailFilterParams,
    perm_where: str = "",
    perm_params: Optional[list] = None,
) -> list:
    """查询明细筛选后的代码/名称映射。"""
    filter_where, filter_params = build_detail_filter_where(params)
    query = (
        "SELECT DISTINCT 代码, 名称 FROM daily_asset_snapshots_rmb "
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
        "total_return": 0,
        "daily_profit_sum": 0,
        "daily_return_rate": 0.0,
        "total_income": 0,
        "currency_stats": {},
    }


def build_detail_statistics(total_row: Optional[dict], currency_stats: Optional[dict] = None) -> dict:
    total_records = int(safe_float(total_row.get("total_records") if total_row else 0))
    total_amount = safe_float(total_row.get("total_amount") if total_row else 0)
    total_return = safe_float(total_row.get("total_return") if total_row else 0)
    daily_profit_sum = safe_float(total_row.get("daily_profit_sum") if total_row else 0)

    daily_return_rate = 0.0
    if total_amount and (total_amount - daily_profit_sum) != 0:
        daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

    return {
        "total_records": total_records,
        "total_amount": round(total_amount, 0),
        "total_return": round(total_return, 0),
        "daily_profit_sum": round(daily_profit_sum, 0),
        "daily_return_rate": round(daily_return_rate, 2),
        "total_income": round(total_return, 0),
        "currency_stats": currency_stats or {},
    }


def get_detail_statistics(cursor, table_name: str, where_sql: str, params: tuple) -> dict:
    columns = DETAIL_AGGREGATE_COLUMNS[table_name]
    query = (
        "SELECT COUNT(*) AS total_records, "
        f"COALESCE(SUM({quote_identifier(columns['amount'])}), 0) AS total_amount, "
        f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS total_return, "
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
            f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS total_return, "
            f"COALESCE(SUM({quote_identifier(columns['daily_profit'])}), 0) AS daily_profit_sum "
            f"FROM {table_name} WHERE 1=1" + where_sql + " GROUP BY 币种"
        )
        cursor.execute(grouped_query, params)
        for row in cursor.fetchall():
            stats = build_detail_statistics({
                "total_records": 0,
                "total_amount": row.get("total_amount"),
                "total_return": row.get("total_return"),
                "daily_profit_sum": row.get("daily_profit_sum"),
            })
            currency_stats[row.get("币种", "未知")] = {
                "total_amount": stats["total_amount"],
                "daily_profit": stats["daily_profit_sum"],
                "total_return": stats["total_return"],
                "total_income": stats["total_income"],
                "daily_return_rate": stats["daily_return_rate"],
            }

    return build_detail_statistics(total_row, currency_stats)


def calculate_detail_statistics(data: list, table_name: str) -> dict:
    """计算明细查询统计项（旧实现，保留用于兼容性）。"""
    total_records = len(data)
    total_amount = sum(safe_float(item.get("计算金额")) for item in data)
    total_return = sum(safe_float(item.get("累计收益")) for item in data)
    daily_profit_sum = sum(safe_float(item.get("日收益")) for item in data)

    daily_return_rate = 0.0
    if total_amount and (total_amount - daily_profit_sum) != 0:
        daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

    currency_stats = {}
    if table_name == "daily_asset_snapshots":
        from collections import defaultdict
        grouped = defaultdict(lambda: {"total_amount": 0.0, "daily_profit": 0.0, "total_return": 0.0})
        for item in data:
            currency = item.get("币种", "未知")
            grouped[currency]["total_amount"] += safe_float(item.get("计算金额"))
            grouped[currency]["daily_profit"] += safe_float(item.get("日收益"))
            grouped[currency]["total_return"] += safe_float(item.get("累计收益"))

        for currency, values in grouped.items():
            c_total = values["total_amount"]
            c_daily = values["daily_profit"]
            c_rate = 0.0
            if c_total and (c_total - c_daily) != 0:
                c_rate = (c_daily / (c_total - c_daily)) * 100
            currency_stats[currency] = {
                "total_amount": round(values["total_amount"], 0),
                "daily_profit": round(values["daily_profit"], 0),
                "total_return": round(values["total_return"], 0),
                "total_income": round(values["total_return"], 0),
                "daily_return_rate": round(c_rate, 2),
            }

    return {
        "total_records": total_records,
        "total_amount": round(total_amount, 0),
        "total_return": round(total_return, 0),
        "daily_profit_sum": round(daily_profit_sum, 0),
        "daily_return_rate": round(daily_return_rate, 2),
        "total_income": round(total_return, 0),
        "currency_stats": currency_stats,
    }


def calc_total_income_for_combination(cursor, date: str, account: str, holder: str, table_name: str = 'daily_asset_snapshots') -> float:
    """计算单个账户-持有人组合截至指定日期的综合累计收益

    注意：当使用 daily_asset_snapshots_rmb 表时，该表已经只包含人民币数据，
    不需要再按币种过滤。当使用其他表时，需要区分人民币和非人民币币种。
    """
    # 判断表类型，确定字段名
    is_rmb_table = table_name == 'daily_asset_snapshots_rmb'
    if table_name == 'daily_asset_snapshots_rmb':
        daily_income_field = '日收益(人民币)'
        cumulative_income_field = '累计收益(人民币)'
    elif table_name == 'daily_asset_snapshots':
        daily_income_field = '日收益(本币)'
        cumulative_income_field = '累计收益(本币)'
    else:
        # 默认表（daily_asset_snapshots）使用本币字段名
        daily_income_field = '日收益(本币)'
        cumulative_income_field = '累计收益(本币)'

    # 对于RMB专用表，查询所有记录（该表只包含RMB数据）
    # 对于其他表，只查询币种为人民币的记录
    currency_condition = "" if is_rmb_table else " AND 币种 = '人民币'"

    cursor.execute(
        f"SELECT SUM(`{daily_income_field}`) AS total_income FROM {table_name} WHERE 日期 <= %s{currency_condition} AND 账户 = %s AND 持有人 = %s",
        (date, account, holder)
    )
    part1 = safe_float(cursor.fetchone()["total_income"])

    # 对于RMB专用表，不需要再查询非人民币币种（表里没有）
    if is_rmb_table:
        return part1

    # 以下逻辑只适用于非RMB专用表（需要处理多币种的情况）
    cursor.execute(
        f"""SELECT SUM(t.`{cumulative_income_field}`) as total_income
           FROM {table_name} AS t
           INNER JOIN (
               SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
               FROM {table_name}
               WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 > 0 AND 账户 = %s AND 持有人 = %s
               GROUP BY 账户, 持有人, 代码, 清仓次数
           ) AS latest_dates
             ON t.账户 = latest_dates.账户 AND t.持有人 = latest_dates.持有人
                AND t.代码 = latest_dates.代码 AND t.清仓次数 = latest_dates.清仓次数
                AND t.日期 = latest_dates.max_date""",
        (date, account, holder)
    )
    part2 = safe_float(cursor.fetchone()["total_income"])

    cursor.execute(
        f"""SELECT SUM(t.`{cumulative_income_field}`) AS total_income
           FROM {table_name} AS t
           INNER JOIN (
               SELECT 账户, 持有人, 代码, MAX(日期) as max_date
               FROM {table_name}
               WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 = 0 AND 账户 = %s AND 持有人 = %s
               GROUP BY 账户, 持有人, 代码
           ) AS latest_dates
             ON t.账户 = latest_dates.账户 AND t.持有人 = latest_dates.持有人
                AND t.代码 = latest_dates.代码 AND t.日期 = latest_dates.max_date""",
        (date, account, holder)
    )
    part3 = safe_float(cursor.fetchone()["total_income"])

    return part1 + part2 + part3


@router.get("/api/init", summary="初始化数据", description="获取下拉框初始化数据（账户、持有人及最大日期）")
def get_init_data(request: Request, currency: Optional[str] = None) -> Dict[str, Any]:
    """获取系统初始化数据，包括最大日期用于前端默认值"""
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(currency)
        perm_where, perm_params = build_permission_where(username)

        query_map = {
            "accounts": f"SELECT DISTINCT 账户 FROM {table_name} WHERE 账户 IS NOT NULL" + perm_where,
            "holders": f"SELECT DISTINCT 持有人 FROM {table_name} WHERE 持有人 IS NOT NULL" + perm_where,
            "names": f"SELECT DISTINCT 名称 FROM {table_name} WHERE 名称 IS NOT NULL" + perm_where,
            "portfolio_types": f"SELECT DISTINCT 投资类型 FROM {table_name} WHERE 投资类型 IS NOT NULL" + perm_where
        }

        result = {}
        for key, query in query_map.items():
            cursor.execute(query, perm_params)
            result[key] = [row[list(row.keys())[0]] for row in cursor.fetchall()]

        max_date_query = f"SELECT MAX(日期) AS max_date FROM {table_name} WHERE 1=1" + perm_where
        cursor.execute(max_date_query, perm_params)
        max_date_result = cursor.fetchone()
        result["max_date"] = max_date_result["max_date"] if max_date_result["max_date"] else None

        perms = get_user_permissions(username)
        result["user_role"] = map_external_role(perms.get("role", "member"))
        result["user_permissions"] = []

        logger.info(f"初始化数据获取成功：用户{username}，最大日期{result['max_date']}，表{table_name}")
        return {
            "success": True,
            "code": 200,
            "message": "初始化数据获取成功",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/available-dates", summary="获取所有可用日期",
            description="返回数据库中存在的所有日期，用于前端日期选择器")
def get_available_dates(currency: Optional[str] = None) -> Dict[str, Any]:
    """获取数据库中所有存在的日期"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(currency)
        query = f"SELECT DISTINCT 日期 FROM {table_name} WHERE 日期 IS NOT NULL ORDER BY 日期 DESC"
        cursor.execute(query)
        dates = [row["日期"] for row in cursor.fetchall()]

        logger.info(f"获取到可用日期 {len(dates)} 个，表{table_name}")
        return {
            "success": True,
            "code": 200,
            "message": "可用日期获取成功",
            "data": dates
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/filters-by-date", summary="按日期获取筛选条件",
             description="根据指定日期，返回该日期下的可用筛选选项")
def get_filters_by_date(date_param: DateParam, request: Request) -> Dict[str, Any]:
    """根据日期筛选可用的账户、持有人等选项"""
    if not validate_date_format(date_param.date):
        raise HTTPException(status_code=400, detail=f"日期格式错误：{date_param.date}")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        target_date = date_param.date

        table_name = get_table_name(date_param.currency)
        perm_where, perm_params = build_permission_where(username)

        type_where = ""
        type_params = []
        if date_param.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [date_param.portfolioType]

        query_map = {
            "accounts": f"SELECT DISTINCT 账户 FROM {table_name} WHERE 日期 = %s AND 账户 IS NOT NULL" + type_where + perm_where,
            "holders": f"SELECT DISTINCT 持有人 FROM {table_name} WHERE 日期 = %s AND 持有人 IS NOT NULL" + type_where + perm_where,
            "names": f"SELECT DISTINCT 名称 FROM {table_name} WHERE 日期 = %s AND 名称 IS NOT NULL" + type_where + perm_where
        }

        result = {}
        for key, query in query_map.items():
            cursor.execute(query, (target_date,) + tuple(type_params) + tuple(perm_params))
            result[key] = [row[list(row.keys())[0]] for row in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "message": f"成功获取{target_date}的筛选条件",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/holders-by-account", summary="按账户获取持有人",
             description="根据指定账户，返回该账户下的可用持有人选项")
def get_holders_by_account(param: AccountParam, request: Request) -> Dict[str, Any]:
    """根据账户筛选可用的持有人选项"""
    account = param.account
    if not account:
        raise HTTPException(status_code=400, detail="账户不能为空")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(param.currency)
        perm_where, perm_params = build_permission_where(username)

        type_where = ""
        type_params = []
        if param.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [param.portfolioType]

        query = f"""
            SELECT DISTINCT 持有人
            FROM {table_name}
            WHERE 账户 = %s AND 持有人 IS NOT NULL
        """ + type_where + perm_where
        cursor.execute(query, (account,) + tuple(type_params) + tuple(perm_params))
        holders = [row["持有人"] for row in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "data": {"holders": holders}
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/detail-filter-options", summary="明细查询筛选候选项",
             description="根据明细筛选条件返回历史快照候选项")
def get_detail_filter_options(params: DetailFilterParams, request: Request) -> Dict[str, Any]:
    """获取历史快照明细查询的联动筛选候选项。"""
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        perm_where, perm_params = build_permission_where(username)

        result = {}
        for response_key, (_, column_name) in DETAIL_OPTION_FIELDS.items():
            result[response_key] = get_detail_distinct_values(
                cursor, params, response_key, column_name, perm_where, perm_params
            )
        result["code_name_map"] = get_detail_code_name_map(cursor, params, perm_where, perm_params)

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
    """查询历史快照明细，返回当前页数据和全量统计。"""
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(normalize_detail_currency(params.currency))
        filter_where, query_params = build_detail_filter_where(params)
        perm_where, perm_params = build_permission_where(username)
        where_sql = filter_where + perm_where
        all_params = tuple(query_params) + tuple(perm_params)
        order_clause = get_detail_order_clause(params, table_name)

        statistics = get_detail_statistics(cursor, table_name, where_sql, all_params)
        offset = (params.page - 1) * params.pageSize
        query = f"SELECT * FROM {table_name} WHERE 1=1" + where_sql + order_clause + " LIMIT %s OFFSET %s"

        cursor.execute(query, all_params + (params.pageSize, offset))
        data = cursor.fetchall()
        data = normalize_field_names(data, table_name)
        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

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


@router.post("/api/data", summary="投资明细查询",
             description="根据指定日期及其他条件筛选投资明细数据，并返回统计信息")
def get_investment_data(params: FilterParams, request: Request) -> Dict[str, Any]:
    """多条件查询投资明细"""

    def sum_field(data_list, field):
        return sum(safe_float(item.get(field)) for item in data_list)

    conn = None
    try:
        if params.date and not validate_date_format(params.date):
            raise HTTPException(status_code=400, detail=f"日期格式错误：{params.date}")

        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(params.currency)
        perm_where, perm_params = build_permission_where(username)

        query = f"SELECT * FROM {table_name} WHERE 1=1"
        query_params = []

        if not params.date:
            return {
                "success": True,
                "code": 200,
                "message": "请选择查询日期",
                "data": [],
                "statistics": {
                    "total_records": 0, "total_amount": 0, "total_return": 0,
                    "daily_profit_sum": 0, "daily_return_rate": 0.0, "total_income": 0
                }
            }

        query += " AND 日期 = %s"
        query_params.append(params.date)

        filters = [
            ("account", "账户 = %s"),
            ("holder", "持有人 = %s"),
            ("name", "名称 LIKE %s"),
            ("portfolioType", "投资类型 = %s")
        ]
        # condition values are hardcoded strings; user input is passed via query_params (parameterized)
        for param_name, condition in filters:
            value = getattr(params, param_name)
            if value:
                query += f" AND {condition}"
                query_params.append(f"%{value}%" if param_name == "name" else value)

        if perm_where:
            query += perm_where
            query_params.extend(perm_params)

        logger.info(f"[DEBUG] 查询表: {table_name}, 币种: {params.currency}, SQL: {query[:100]}...")
        cursor.execute(query, query_params)
        data = cursor.fetchall()
        logger.info(f"[DEBUG] 查询结果: {len(data)} 条记录")

        if data:
            logger.info(f"[DEBUG] 第一条记录原始字段: {list(data[0].keys())}")

        # 统一字段名映射（处理人民币表和本币表的字段名差异）
        data = normalize_field_names(data, table_name)

        if data:
            logger.info(f"[DEBUG] 第一条记录映射后字段: {list(data[0].keys())}")
            logger.info(f"[DEBUG] 计算金额值: {data[0].get('计算金额')}")

        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

        if perms["type"] == "restricted":
            data = [apply_coefficient_to_record(item, username) for item in data]

        total_records = len(data)
        total_amount = sum_field(data, "计算金额")
        total_return = sum_field(data, "累计收益")
        daily_profit_sum = sum_field(data, "日收益")

        if perms["type"] == "restricted":
            effective_combos = get_effective_combinations(username, params.account, params.holder)
            total_income = 0.0
            for combo in effective_combos:
                if params.portfolioType:
                    cursor.execute(
                        f"SELECT DISTINCT 投资类型 FROM {table_name} WHERE 账户 = %s AND 持有人 = %s LIMIT 1",
                        (combo["account"], combo["holder"])
                    )
                    row = cursor.fetchone()
                    if not row or row["投资类型"] != params.portfolioType:
                        continue
                combo_income = calc_total_income_for_combination(
                    cursor, params.date, combo["account"], combo["holder"], table_name
                )
                total_income += combo_income * combo["coefficient"]
        else:
            total_income = calc_total_income_for_combination(
                cursor, params.date, params.account or "", params.holder or "", table_name
            )

        daily_return_rate = 0.0
        if total_amount and (total_amount - daily_profit_sum) != 0:
            daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

        # 按币种分组统计（仅本币表需要）
        currency_stats = {}
        if table_name == 'daily_asset_snapshots':
            from collections import defaultdict
            cstats = defaultdict(lambda: {
                'total_amount': 0.0,
                'daily_profit': 0.0,
                'total_return': 0.0,
            })
            for item in data:
                currency = item.get('币种', '未知')
                cstats[currency]['total_amount'] += safe_float(item.get('计算金额'))
                cstats[currency]['daily_profit'] += safe_float(item.get('日收益'))
                cstats[currency]['total_return'] += safe_float(item.get('累计收益'))

            for currency, vals in cstats.items():
                c_total = vals['total_amount']
                c_daily = vals['daily_profit']
                c_rate = 0.0
                if c_total > 0 and (c_total - c_daily) != 0:
                    c_rate = round((c_daily / (c_total - c_daily)) * 100, 2)
                currency_stats[currency] = {
                    'total_amount': round(vals['total_amount'], 0),
                    'daily_profit': round(vals['daily_profit'], 0),
                    'total_return': round(vals['total_return'], 0),
                    'total_income': round(vals['total_return'], 0),
                    'daily_return_rate': c_rate,
                }

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{total_records}条记录",
            "data": data,
            "statistics": {
                "total_records": total_records,
                "total_amount": round(total_amount, 0),
                "total_return": round(total_return, 0),
                "daily_profit_sum": round(daily_profit_sum, 0),
                "daily_return_rate": round(daily_return_rate, 2),
                "total_income": round(total_income, 0),
                "currency_stats": currency_stats
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/daily-收益", summary="日收益统计",
             description="获取符合条件的最近20条交易日的每日收益总和（用于柱状图展示）")
def get_daily_收益(params: DateRangeParam, request: Request) -> Dict[str, Any]:
    """获取最近20个有效交易日的每日收益总和"""
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 根据币种选择数据表
        table_name = get_table_name(params.currency)

        query_dates = """
            SELECT 日期
            FROM (
                SELECT 日期, COUNT(DISTINCT 市场) AS market_count
                FROM trade_date
                WHERE 市场 IN ('A股', '港股', '美股')
                GROUP BY 日期
                HAVING market_count = 3
            ) AS valid_dates
            ORDER BY 日期 DESC
            LIMIT 20
        """
        cursor.execute(query_dates)
        valid_dates = cursor.fetchall()

        if not valid_dates:
            raise HTTPException(status_code=404, detail="未找到符合条件的交易日数据")

        date_list = [item["日期"] for item in valid_dates]
        date_list.sort()

        placeholders = ", ".join(["%s"] * len(date_list))

        type_where = ""
        type_params = []
        if params.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [params.portfolioType]

        # 根据表名确定日收益字段
        daily_income_field = '日收益(人民币)' if table_name == 'daily_asset_snapshots_rmb' else '日收益'

        if perms["type"] == "restricted":
            profit_map = {}
            for combo in perms["allowed_combinations"]:
                # placeholders are safe: constructed from ["%s"] * len(date_list), date_list comes from DB
                query_profit = f"""
                    SELECT 日期, SUM(`{daily_income_field}`) AS 收益
                    FROM {table_name}
                    WHERE 日期 IN ({placeholders})
                      AND 账户 = %s AND 持有人 = %s
                    GROUP BY 日期
                    ORDER BY 日期 ASC
                """ + type_where
                cursor.execute(query_profit, date_list + [combo["account"], combo["holder"]] + type_params)
                for row in cursor.fetchall():
                    date_val = row["日期"]
                    profit = float(row["收益"]) * combo["coefficient"]
                    profit_map[date_val] = profit_map.get(date_val, 0) + profit
        else:
            # placeholders are safe: constructed from ["%s"] * len(date_list), date_list comes from DB
            query_profit = f"""
                SELECT 日期, SUM(`{daily_income_field}`) AS 收益
                FROM {table_name}
                WHERE 日期 IN ({placeholders})
                GROUP BY 日期
                ORDER BY 日期 ASC
            """ + type_where
            cursor.execute(query_profit, date_list + type_params)
            profit_map = {item["日期"]: float(item["收益"]) for item in cursor.fetchall()}

        result = [
            {"date": date, "收益": round(profit_map.get(date, 0))}
            for date in date_list
        ]

        return {
            "success": True,
            "code": 200,
            "message": "日收益数据获取成功",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
