"""Net value (NAV) management endpoints — CRUD for daily_nav table."""

from datetime import datetime
from typing import Dict, Any, Optional
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin
from models.schemas import NavRecordCreate, NavRecordUpdate, NavRecordFilter

import logging

logger = logging.getLogger(__name__)
router = APIRouter()

NAV_TABLE = "daily_nav"
ALLOWED_SORT_COLUMNS = frozenset({"代码", "名称", "日期", "净值"})


def _clear_downstream_nav(conn, code: str, from_date: str) -> int:
    """将快照表中指定代码从 from_date 起的净值置为 NULL，返回受影响行数。"""
    cursor = conn.cursor()
    total = 0
    # 本币表列名为"净值"，人民币表列名为"净值(人民币)"
    table_nav_col = {
        "daily_asset_snapshots": "净值",
        "daily_asset_snapshots_rmb": "净值(人民币)",
    }
    for table, nav_col in table_nav_col.items():
        cursor.execute(
            f"UPDATE {table} SET `{nav_col}` = NULL WHERE 代码 = %s AND 日期 >= %s",
            (code, from_date)
        )
        total += cursor.rowcount
    cursor.close()
    return total


@router.get("/api/admin/nav/options", summary="获取净值筛选选项",
            description="获取净值管理筛选所需的代码和市场去重列表")
def get_nav_options(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT DISTINCT 代码 FROM daily_nav ORDER BY 代码")
        codes = [row["代码"] for row in cursor.fetchall()]

        cursor.execute("SELECT DISTINCT 市场 FROM trade_date ORDER BY 市场")
        markets = [row["市场"] for row in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "message": "获取筛选选项成功",
            "data": {"codes": codes, "markets": markets}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/admin/nav/max-dates", summary="获取各市场最大交易日",
            description="获取 trade_date 中每个市场的最大日期，用于默认显示")
def get_nav_max_dates(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT 市场, MAX(日期) AS max_date FROM trade_date GROUP BY 市场 ORDER BY 市场"
        )
        rows = cursor.fetchall()
        max_dates = {row["市场"]: row["max_date"].strftime("%Y-%m-%d") if hasattr(row["max_date"], "strftime") else str(row["max_date"])[:10]
                     for row in rows}

        return {
            "success": True,
            "code": 200,
            "message": "获取最大交易日成功",
            "data": max_dates
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/nav/list", summary="查询净值列表",
             description="根据条件筛选净值记录，支持分页和排序。名称通过 LEFT JOIN asset_codes 获取")
def list_nav_records(filter_data: NavRecordFilter, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        where_clauses = []
        params = []

        if filter_data.keyword:
            kw = f"%{filter_data.keyword}%"
            where_clauses.append("(n.代码 LIKE %s OR ac.名称 LIKE %s)")
            params.extend([kw, kw])
        else:
            if filter_data.code:
                where_clauses.append("n.代码 = %s")
                params.append(filter_data.code)

            if filter_data.name:
                where_clauses.append("ac.名称 LIKE %s")
                params.append(f"%{filter_data.name}%")

        if filter_data.market:
            where_clauses.append(
                "n.日期 IN (SELECT 日期 FROM trade_date WHERE 市场 = %s)"
            )
            params.append(filter_data.market)

        if filter_data.date_start:
            where_clauses.append("n.日期 >= %s")
            params.append(filter_data.date_start)

        if filter_data.date_end:
            where_clauses.append("n.日期 <= %s")
            params.append(filter_data.date_end)

        where_sql = ""
        if where_clauses:
            where_sql = "WHERE " + " AND ".join(where_clauses)

        # 名称由 asset_codes JOIN 获取，不存 daily_nav
        sort_field = filter_data.sort_field if filter_data.sort_field in ALLOWED_SORT_COLUMNS else "日期"
        sort_col = f"ac.`{sort_field}`" if sort_field == "名称" else f"n.`{sort_field}`"
        sort_order = "DESC" if (filter_data.sort_order or "desc").lower() == "desc" else "ASC"
        order_sql = f"ORDER BY {sort_col} {sort_order}"
        if sort_field != "日期":
            order_sql += ", n.日期 DESC"

        page_size = max(1, min(filter_data.page_size, 100))
        offset = filter_data.page * page_size

        query = (
            f"SELECT n.*, ac.名称 "
            f"FROM {NAV_TABLE} n "
            f"LEFT JOIN asset_codes ac ON ac.代码 = n.代码 "
            f"{where_sql} {order_sql} LIMIT %s OFFSET %s"
        )
        count_query = (
            f"SELECT COUNT(*) AS total FROM {NAV_TABLE} n "
            f"LEFT JOIN asset_codes ac ON ac.代码 = n.代码 "
            f"{where_sql}"
        )

        cursor.execute(query, params + [page_size, offset])
        rows = cursor.fetchall()

        cursor.execute(count_query, params)
        total = cursor.fetchone()["total"]

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{len(rows)}条记录",
            "data": rows,
            "total": total
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/nav", summary="新增净值记录",
             description="新增一条 daily_nav 记录")
def create_nav_record(nav_data: NavRecordCreate, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"SELECT * FROM {NAV_TABLE} WHERE 代码 = %s AND 日期 = %s",
            (nav_data.code, nav_data.date)
        )
        if cursor.fetchone():
            raise HTTPException(
                status_code=409,
                detail=f"代码 {nav_data.code} 在 {nav_data.date} 的净值记录已存在"
            )

        cursor.execute(
            f"INSERT INTO {NAV_TABLE} (代码, 日期, 净值) VALUES (%s, %s, %s)",
            (nav_data.code, nav_data.date, nav_data.nav_value)
        )
        conn.commit()

        cleared = _clear_downstream_nav(conn, nav_data.code, nav_data.date)
        conn.commit()
        logger.info(f"新增净值: 代码={nav_data.code} 日期={nav_data.date} 净值={nav_data.nav_value}, 清除快照{cleared}行")

        return {
            "success": True,
            "code": 200,
            "message": "净值记录新增成功",
            "data": {"代码": nav_data.code, "日期": nav_data.date}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.put("/api/admin/nav/{code}/{date}", summary="更新净值记录",
            description="更新指定代码和日期的净值")
def update_nav_record(code: str, date: str, nav_data: NavRecordUpdate, request: Request) -> Dict[str, Any]:
    require_admin(request)
    code = unquote(code)
    date = unquote(date)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"SELECT * FROM {NAV_TABLE} WHERE 代码 = %s AND 日期 = %s",
            (code, date)
        )
        if not cursor.fetchone():
            raise HTTPException(
                status_code=404,
                detail=f"代码 {code} 在 {date} 的净值记录不存在"
            )

        cursor.execute(
            f"UPDATE {NAV_TABLE} SET 净值 = %s WHERE 代码 = %s AND 日期 = %s",
            (nav_data.nav_value, code, date)
        )
        conn.commit()

        cleared = _clear_downstream_nav(conn, code, date)
        conn.commit()
        logger.info(f"更新净值: 代码={code} 日期={date} 净值={nav_data.nav_value}, 清除快照{cleared}行")

        return {
            "success": True,
            "code": 200,
            "message": "净值记录更新成功",
            "data": {"代码": code, "日期": date}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/nav/{code}/{date}", summary="删除净值记录",
               description="删除指定代码和日期的净值记录")
def delete_nav_record(code: str, date: str, request: Request) -> Dict[str, Any]:
    require_admin(request)
    code = unquote(code)
    date = unquote(date)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"SELECT * FROM {NAV_TABLE} WHERE 代码 = %s AND 日期 = %s",
            (code, date)
        )
        if not cursor.fetchone():
            raise HTTPException(
                status_code=404,
                detail=f"代码 {code} 在 {date} 的净值记录不存在"
            )

        cursor.execute(
            f"DELETE FROM {NAV_TABLE} WHERE 代码 = %s AND 日期 = %s",
            (code, date)
        )
        conn.commit()

        cleared = _clear_downstream_nav(conn, code, date)
        conn.commit()
        logger.info(f"删除净值: 代码={code} 日期={date}, 清除快照{cleared}行")

        return {
            "success": True,
            "code": 200,
            "message": "净值记录删除成功",
            "data": {"代码": code, "日期": date}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
