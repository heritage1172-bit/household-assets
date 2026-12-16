"""Asset code mapping management endpoints — CRUD and filter options."""

from typing import Dict, Any
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin
from models.schemas import AssetCodeCreate, AssetCodeUpdate, AssetCodeFilter

import logging

logger = logging.getLogger(__name__)
router = APIRouter()

ASSET_CODE_SORT_COLUMNS = frozenset({
    "代码", "名称", "币种", "资产大类", "资产小类", "净值类别"
})


@router.get("/api/admin/asset-codes", summary="获取资产代码列表",
            description="获取asset_codes表中所有代码、名称、币种映射")
def list_asset_codes(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT 代码, 名称, 币种 FROM asset_codes ORDER BY 代码")
        codes = cursor.fetchall()
        return {
            "success": True,
            "code": 200,
            "message": "获取资产代码成功",
            "data": codes
        }
    except Exception as e:
        logger.error(f"获取资产代码失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取资产代码失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/admin/asset-codes/options", summary="获取资产代码筛选选项",
            description="获取资产代码筛选所需的资产大类、资产小类、市场、币种去重列表")
def get_asset_code_options(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        options = {}
        for field in ("TS代码", "TS类别", "AK代码", "AK类别",
                       "资产大类", "资产小类", "资产细分", "资产地区", "资产形态",
                       "资产配置", "净值类别", "资产市场", "币种"):
            cursor.execute(
                f"SELECT DISTINCT `{field}` FROM asset_codes WHERE `{field}` IS NOT NULL AND `{field}` != '' ORDER BY `{field}`"
            )
            options[field] = [row[field] for row in cursor.fetchall()]

        return {
            "success": True,
            "code": 200,
            "message": "获取筛选选项成功",
            "data": options
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/admin/asset-codes/{code}", summary="获取单个资产代码",
            description="根据代码获取名称和币种")
def get_asset_code(code: str, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT 代码, 名称, 币种 FROM asset_codes WHERE 代码 = %s", (code,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="资产代码不存在")
        return {
            "success": True,
            "code": 200,
            "message": "获取资产代码成功",
            "data": row
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/admin/asset-codes/{code}/full", summary="获取单个资产代码完整信息",
            description="根据代码获取asset_codes表中所有字段")
def get_asset_code_full(code: str, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM asset_codes WHERE 代码 = %s", (code,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="资产代码不存在")
        return {
            "success": True,
            "code": 200,
            "message": "获取资产代码成功",
            "data": row
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/asset-codes", summary="新增资产代码映射",
             description="新增一条asset_codes记录，代码不能重复")
def create_asset_code(asset_data: AssetCodeCreate, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM asset_codes WHERE 代码 = %s", (asset_data.code,))
        existing = cursor.fetchone()
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"代码 {asset_data.code} 已存在，不可重复添加"
            )

        cursor.execute(
            """INSERT INTO asset_codes
               (代码, 名称, TS代码, TS类别, AK代码, AK类别,
                资产大类, 资产小类, 资产细分, 资产地区, 资产形态, 资产配置, 净值类别, 资产市场, 币种)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (asset_data.code, asset_data.name,
             asset_data.ts_code, asset_data.ts_category,
             asset_data.ak_code, asset_data.ak_category,
             asset_data.asset_major, asset_data.asset_minor,
             asset_data.asset_detail, asset_data.asset_region,
             asset_data.asset_form,
             asset_data.asset_allocation,
             asset_data.nav_category, asset_data.asset_market,
             asset_data.currency)
        )
        conn.commit()

        logger.info(f"新增资产代码映射成功: 代码={asset_data.code}")
        return {
            "success": True,
            "code": 200,
            "message": "资产代码映射新增成功",
            "data": {"代码": asset_data.code}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.put("/api/admin/asset-codes/{code}", summary="更新资产代码映射",
            description="更新asset_codes记录，除代码外所有字段可选。名称或币种变更时自动同步到交易表和快照表")
def update_asset_code(code: str, asset_data: AssetCodeUpdate, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM asset_codes WHERE 代码 = %s", (code,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"资产代码 {code} 不存在")

        old_name = existing.get("名称")
        old_currency = existing.get("币种")

        set_clauses = []
        params = []
        field_map = {
            "name": "名称", "ts_code": "TS代码", "ts_category": "TS类别",
            "ak_code": "AK代码", "ak_category": "AK类别",
            "asset_major": "资产大类", "asset_minor": "资产小类",
            "asset_detail": "资产细分", "asset_region": "资产地区",
            "asset_form": "资产形态",
            "asset_allocation": "资产配置",
            "nav_category": "净值类别", "asset_market": "资产市场",
            "currency": "币种"
        }
        for attr, col in field_map.items():
            val = getattr(asset_data, attr)
            if val is not None:
                set_clauses.append(f"`{col}` = %s")
                params.append(val)

        if not set_clauses:
            raise HTTPException(status_code=400, detail="没有需要更新的字段")

        params.append(code)
        cursor.execute(
            f"UPDATE asset_codes SET {', '.join(set_clauses)} WHERE 代码 = %s",
            params
        )
        conn.commit()

        new_name = asset_data.name if asset_data.name is not None else old_name
        new_currency = asset_data.currency if asset_data.currency is not None else old_currency

        sync_count = 0
        if asset_data.name is not None and new_name != old_name:
            for table in ("asset_transactions", "daily_asset_snapshots", "daily_asset_snapshots_rmb"):
                cursor.execute(f"UPDATE {table} SET 名称 = %s WHERE 代码 = %s", (new_name, code))
                sync_count += cursor.rowcount
                conn.commit()
            logger.info(f"资产代码 {code} 名称从 '{old_name}' 更新为 '{new_name}'，已同步 {sync_count} 条记录")

        if asset_data.currency is not None and new_currency != old_currency:
            for table in ("asset_transactions", "daily_asset_snapshots", "daily_asset_snapshots_rmb"):
                cursor.execute(f"UPDATE {table} SET 币种 = %s WHERE 代码 = %s", (new_currency, code))
                sync_count += cursor.rowcount
                conn.commit()
            logger.info(f"资产代码 {code} 币种从 '{old_currency}' 更新为 '{new_currency}'，已同步 {sync_count} 条记录")

        return {
            "success": True,
            "code": 200,
            "message": "资产代码映射更新成功",
            "data": {"代码": code}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/asset-codes/{code}", summary="删除资产代码映射",
               description="删除asset_codes记录，删除前检查交易表和快照表中的引用")
def delete_asset_code(code: str, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM asset_codes WHERE 代码 = %s", (code,))
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"资产代码 {code} 不存在")

        refs = {}
        for table in ("asset_transactions", "daily_asset_snapshots", "daily_asset_snapshots_rmb"):
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {table} WHERE 代码 = %s", (code,))
            refs[table] = cursor.fetchone()["cnt"]

        total_refs = sum(refs.values())
        if total_refs > 0:
            detail = "、".join(f"{t}({c}条)" for t, c in refs.items() if c > 0)
            raise HTTPException(
                status_code=409,
                detail=f"该代码被 {total_refs} 条记录引用（{detail}），无法删除"
            )

        cursor.execute("DELETE FROM asset_codes WHERE 代码 = %s", (code,))
        conn.commit()

        logger.info(f"删除资产代码映射成功: 代码={code}")
        return {
            "success": True,
            "code": 200,
            "message": "资产代码映射删除成功",
            "data": {"代码": code}
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/asset-codes/list", summary="查询资产代码映射列表",
             description="根据条件筛选资产代码映射，支持分页和排序")
def list_asset_codes_paginated(filter_data: AssetCodeFilter, request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = "SELECT * FROM asset_codes WHERE 1=1"
        count_query = "SELECT COUNT(*) as total FROM asset_codes WHERE 1=1"
        params = []

        if filter_data.keyword:
            kw = f"%{filter_data.keyword}%"
            query += " AND (代码 LIKE %s OR 名称 LIKE %s OR TS代码 LIKE %s OR AK代码 LIKE %s)"
            count_query += " AND (代码 LIKE %s OR 名称 LIKE %s OR TS代码 LIKE %s OR AK代码 LIKE %s)"
            params.extend([kw, kw, kw, kw])

        if filter_data.asset_major:
            query += " AND 资产大类 = %s"
            count_query += " AND 资产大类 = %s"
            params.append(filter_data.asset_major)

        if filter_data.asset_minor:
            query += " AND 资产小类 = %s"
            count_query += " AND 资产小类 = %s"
            params.append(filter_data.asset_minor)

        if filter_data.nav_category:
            query += " AND 净值类别 = %s"
            count_query += " AND 净值类别 = %s"
            params.append(filter_data.nav_category)

        if filter_data.asset_market:
            query += " AND 资产市场 = %s"
            count_query += " AND 资产市场 = %s"
            params.append(filter_data.asset_market)

        if filter_data.currency:
            query += " AND 币种 = %s"
            count_query += " AND 币种 = %s"
            params.append(filter_data.currency)

        sort_field = filter_data.sort_field if filter_data.sort_field in ASSET_CODE_SORT_COLUMNS else "代码"
        sort_order = "DESC" if (filter_data.sort_order or "asc").lower() == "desc" else "ASC"
        query += f" ORDER BY `{sort_field}` {sort_order}"

        page_size = max(1, min(filter_data.page_size, 100))
        offset = filter_data.page * page_size
        query += " LIMIT %s OFFSET %s"
        params.append(page_size)
        params.append(offset)

        cursor.execute(query, params)
        rows = cursor.fetchall()

        cursor.execute(count_query, params[:len(params) - 2])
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
