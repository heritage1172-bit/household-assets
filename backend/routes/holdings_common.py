"""Shared helpers for holdings, filter_options, and detail_query route modules."""

from typing import Dict, Optional
from fastapi import HTTPException


def safe_float(value, default=0.0):
    try:
        return float(value or default)
    except (ValueError, TypeError):
        return default


def validate_date_format(date_str: str) -> bool:
    from datetime import datetime
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def get_table_name(currency: Optional[str]) -> str:
    table_map = {
        '人民币': 'daily_asset_snapshots_rmb',
        '本币': 'daily_asset_snapshots'
    }
    if currency is None:
        return table_map['人民币']
    if currency not in table_map:
        raise HTTPException(status_code=400, detail=f"不支持的币种：{currency}")
    return table_map[currency]


def normalize_field_names(data: list, table_name: str) -> list:
    """将不同数据表的字段名统一映射为标准字段名"""
    if not data:
        return data

    field_mappings = {
        '计算金额': ['计算金额(人民币)', '计算金额(本币)'],
        '累计收益': ['累计收益(人民币)', '累计收益(本币)'],
        '日收益': ['日收益(人民币)', '日收益(本币)'],
        '年化收益率': ['年化收益率', '年化收益率(本币)'],
        '净值': ['净值(人民币)', '净值'],
        '计算净值': ['计算净值(人民币)', '计算净值'],
    }

    sample = data[0]
    source_fields = set(sample.keys())

    source_to_standard = {}
    for standard_field, possible_sources in field_mappings.items():
        for source_field in possible_sources:
            if source_field in source_fields:
                source_to_standard[source_field] = standard_field
                break

    if not source_to_standard:
        return data

    normalized_data = []
    for row in data:
        new_row = {}
        for key, value in row.items():
            new_key = source_to_standard.get(key, key)
            new_row[new_key] = value
        normalized_data.append(new_row)

    return normalized_data


def get_user_ratios(conn, username: str, date: str) -> Dict[str, float]:
    """Get user's ratio bindings for a given date."""
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        "SELECT 账户, 持有人, 持有比例 FROM user_account_bindings "
        "WHERE 用户 = %s AND 生效日期 <= %s AND (失效日期 IS NULL OR 失效日期 >= %s)",
        (username, date, date),
    )
    rows = cursor.fetchall()
    ratios = {}
    for r in rows:
        key = f"{r['账户']}|{r['持有人']}"
        ratios[key] = float(r["持有比例"])
    return ratios


def apply_ratios_to_records(data: list, ratios: Dict[str, float], fields: list = None) -> list:
    """Multiply financial fields by user's ratio for each record.

    Args:
        data: list of record dicts
        ratios: dict of "账户|持有人" -> ratio (0.0~1.0)
        fields: list of field names to multiply; defaults to ["计算金额", "累计收益", "日收益"]
    """
    if not ratios:
        return data
    if fields is None:
        fields = ["计算金额", "累计收益", "日收益"]
    for item in data:
        key = f"{item.get('账户', '')}|{item.get('持有人', '')}"
        coeff = ratios.get(key, 1.0)
        if coeff != 1.0:
            for field in fields:
                if field in item:
                    item[field] = round(safe_float(item.get(field)) * coeff, 2)
    return data


def build_ratio_join(username: str, date: str, table_alias: str = "s",
                     join_alias: str = "ub_r") -> tuple:
    """Build LEFT JOIN clause for ratio-based value scaling in SQL aggregation queries.

    Used together with build_ratio_where: WHERE filters visible rows, JOIN provides
    the ratio multiplier for SUM aggregations.

    Returns:
        (join_clause, multiply_expr, join_params)
        - join_clause: LEFT JOIN fragment to insert after the main FROM table
        - multiply_expr: SQL expression to multiply values by ratio, e.g. "COALESCE(ub_r.持有比例, 1.0)"
        - join_params: list of [username, date, date] for the JOIN placeholders
    """
    join_clause = f"""
        LEFT JOIN user_account_bindings {join_alias}
            ON {join_alias}.账户 = {table_alias}.账户
            AND {join_alias}.持有人 = {table_alias}.持有人
            AND {join_alias}.用户 = %s
            AND {join_alias}.生效日期 <= %s
            AND ({join_alias}.失效日期 IS NULL OR {join_alias}.失效日期 >= %s)
    """
    multiply_expr = f"COALESCE({join_alias}.持有比例, 1.0)"
    return join_clause, multiply_expr, [username, date, date]


def build_ratio_where(user_ratios: Dict[str, float], table_alias: str = "") -> tuple:
    """根据用户绑定比例构建 (账户, 持有人) IN (...) 权限过滤条件。
    返回 (sql_fragment, params_list)。ratios 为空时返回 (" AND 1=0", [])。
    table_alias 非空时给列名加表别名，避免与 JOIN user_account_bindings 后的同名列歧义。
    """
    if not user_ratios:
        return " AND 1=0", []
    prefix = f"{table_alias}." if table_alias else ""
    placeholders = []
    params = []
    for key in user_ratios:
        account, holder = key.split("|", 1)
        placeholders.append("(%s, %s)")
        params.extend([account, holder])
    return f" AND ({prefix}账户, {prefix}持有人) IN ({', '.join(placeholders)})", params
