"""Filter/dropdown option endpoints for the dashboard."""

from datetime import date as date_type
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import get_current_username, get_user_permissions
from routes.holdings_common import (
    get_user_ratios,
    build_ratio_where,
    validate_date_format,
    get_table_name,
)
from models.schemas import DateParam, DateRangeParam, AccountParam, HolderParam

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/available-dates", summary="获取所有可用日期",
            description="返回数据库中存在的所有日期，用于前端日期选择器")
def get_available_dates(currency: Optional[str] = None) -> Dict[str, Any]:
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
    if not validate_date_format(date_param.date):
        raise HTTPException(status_code=400, detail=f"日期格式错误：{date_param.date}")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        target_date = date_param.date

        table_name = get_table_name(date_param.currency)
        perms = get_user_permissions(username)
        is_admin = perms.get("type") == "all"
        ratio_where, ratio_params = "", []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date_type.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        filter_where = ""
        filter_params = []
        if date_param.portfolioType:
            filter_where += " AND 投资类型 = %s"
            filter_params.append(date_param.portfolioType)
        if date_param.portfolioSubtype:
            filter_where += " AND 投资子类型 = %s"
            filter_params.append(date_param.portfolioSubtype)

        # 优化：合并 6 个 DISTINCT 为 1 次 GROUP_CONCAT 查询
        cursor.execute(f"SET SESSION group_concat_max_len = 1048576")
        cursor.execute(f"""
            SELECT
                GROUP_CONCAT(DISTINCT 账户 ORDER BY 账户 SEPARATOR '||') AS accounts,
                GROUP_CONCAT(DISTINCT 持有人 ORDER BY 持有人 SEPARATOR '||') AS holders,
                GROUP_CONCAT(DISTINCT 名称 ORDER BY 名称 SEPARATOR '||') AS names,
                GROUP_CONCAT(DISTINCT 币种 ORDER BY 币种 SEPARATOR '||') AS currencies,
                GROUP_CONCAT(DISTINCT 投资类型 ORDER BY 投资类型 SEPARATOR '||') AS portfolio_types,
                GROUP_CONCAT(DISTINCT 投资子类型 ORDER BY 投资子类型 SEPARATOR '||') AS portfolio_subtypes
            FROM {table_name}
            WHERE 日期 = %s
            {filter_where}
            {ratio_where}
        """, (target_date,) + tuple(filter_params) + tuple(ratio_params))
        row = cursor.fetchone()

        def split_or_empty(val):
            return val.split('||') if val else []

        result = {
            "accounts": split_or_empty(row['accounts']) if row else [],
            "holders": split_or_empty(row['holders']) if row else [],
            "names": split_or_empty(row['names']) if row else [],
            "currencies": split_or_empty(row['currencies']) if row else [],
            "portfolio_types": split_or_empty(row['portfolio_types']) if row else [],
            "portfolio_subtypes": split_or_empty(row['portfolio_subtypes']) if row else [],
        }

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


@router.post("/api/filters-by-date-range", summary="按日期范围获取筛选条件",
             description="根据指定日期范围，返回该范围内的可用筛选选项（账户/持有人/投资类型/投资子类型）")
def get_filters_by_date_range(params: DateRangeParam, request: Request) -> Dict[str, Any]:
    if not validate_date_format(params.start_date):
        raise HTTPException(status_code=400, detail=f"开始日期格式错误：{params.start_date}")
    if not validate_date_format(params.end_date):
        raise HTTPException(status_code=400, detail=f"结束日期格式错误：{params.end_date}")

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

        filter_where = ""
        filter_params = []
        if params.portfolioType:
            filter_where += " AND 投资类型 = %s"
            filter_params.append(params.portfolioType)
        if params.portfolioSubtype:
            filter_where += " AND 投资子类型 = %s"
            filter_params.append(params.portfolioSubtype)

        cursor.execute(f"SET SESSION group_concat_max_len = 1048576")
        cursor.execute(f"""
            SELECT
                GROUP_CONCAT(DISTINCT 账户 ORDER BY 账户 SEPARATOR '||') AS accounts,
                GROUP_CONCAT(DISTINCT 持有人 ORDER BY 持有人 SEPARATOR '||') AS holders,
                GROUP_CONCAT(DISTINCT 名称 ORDER BY 名称 SEPARATOR '||') AS names,
                GROUP_CONCAT(DISTINCT 币种 ORDER BY 币种 SEPARATOR '||') AS currencies,
                GROUP_CONCAT(DISTINCT 投资类型 ORDER BY 投资类型 SEPARATOR '||') AS portfolio_types,
                GROUP_CONCAT(DISTINCT 投资子类型 ORDER BY 投资子类型 SEPARATOR '||') AS portfolio_subtypes
            FROM {table_name}
            WHERE 日期 >= %s AND 日期 <= %s
            {filter_where}
            {ratio_where}
        """, (params.start_date, params.end_date) + tuple(filter_params) + tuple(ratio_params))
        row = cursor.fetchone()

        def split_or_empty(val):
            return val.split('||') if val else []

        result = {
            "accounts": split_or_empty(row['accounts']) if row else [],
            "holders": split_or_empty(row['holders']) if row else [],
            "names": split_or_empty(row['names']) if row else [],
            "currencies": split_or_empty(row['currencies']) if row else [],
            "portfolio_types": split_or_empty(row['portfolio_types']) if row else [],
            "portfolio_subtypes": split_or_empty(row['portfolio_subtypes']) if row else [],
        }

        return {
            "success": True,
            "code": 200,
            "message": f"成功获取{params.start_date}～{params.end_date}的筛选条件",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/holders-by-account", summary="按账户获取持有人",
             description="根据指定账户，返回该账户下的可用持有人选项")
def get_holders_by_account(param: AccountParam, request: Request) -> Dict[str, Any]:
    account = param.account
    if not account:
        raise HTTPException(status_code=400, detail="账户不能为空")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(param.currency)
        perms = get_user_permissions(username)
        is_admin = perms.get("type") == "all"
        ratio_where, ratio_params = "", []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date_type.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        type_where = ""
        type_params = []
        if param.portfolioType:
            type_where += " AND 投资类型 = %s"
            type_params.append(param.portfolioType)
        if param.portfolioSubtype:
            type_where += " AND 投资子类型 = %s"
            type_params.append(param.portfolioSubtype)

        query = f"""
            SELECT DISTINCT 持有人
            FROM {table_name}
            WHERE 账户 = %s AND 持有人 IS NOT NULL
        """ + type_where + ratio_where
        cursor.execute(query, (account,) + tuple(type_params) + tuple(ratio_params))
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


@router.post("/api/accounts-by-holder", summary="按持有人获取账户",
             description="根据指定持有人，返回该持有人下的可用账户选项")
def get_accounts_by_holder(param: HolderParam, request: Request) -> Dict[str, Any]:
    holder = param.holder
    if not holder:
        raise HTTPException(status_code=400, detail="持有人不能为空")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(param.currency)
        perms = get_user_permissions(username)
        is_admin = perms.get("type") == "all"
        ratio_where, ratio_params = "", []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date_type.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        type_where = ""
        type_params = []
        if param.portfolioType:
            type_where += " AND 投资类型 = %s"
            type_params.append(param.portfolioType)
        if param.portfolioSubtype:
            type_where += " AND 投资子类型 = %s"
            type_params.append(param.portfolioSubtype)

        query = f"""
            SELECT DISTINCT 账户
            FROM {table_name}
            WHERE 持有人 = %s AND 账户 IS NOT NULL
        """ + type_where + ratio_where
        cursor.execute(query, (holder,) + tuple(type_params) + tuple(ratio_params))
        accounts = [row["账户"] for row in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "data": {"accounts": accounts}
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
