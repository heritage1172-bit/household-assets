"""Trade record management endpoints — CRUD for asset_transactions table."""

TRADE_TABLE = "asset_transactions"

from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin
from models.schemas import TradeRecordCreate, TradeRecordUpdate, TradeRecordFilter

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------- Asset Codes ----------------------

@router.get("/api/admin/asset-codes", summary="获取资产代码列表",
            description="获取asset_codes表中所有代码、名称、币种映射")
def list_asset_codes(request: Request) -> Dict[str, Any]:
    """列出所有资产代码及其名称和币种"""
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


@router.get("/api/admin/asset-codes/{code}", summary="获取单个资产代码",
            description="根据代码获取名称和币种")
def get_asset_code(code: str, request: Request) -> Dict[str, Any]:
    """获取单个资产代码信息"""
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
        if filter_data.code:
            query += " AND 代码 = %s"
            params.append(filter_data.code)
        if filter_data.start_date:
            query += " AND 日期 >= %s"
            params.append(filter_data.start_date)
        if filter_data.end_date:
            query += " AND 日期 <= %s"
            params.append(filter_data.end_date)
        if filter_data.operation:
            query += " AND 操作 = %s"
            params.append(filter_data.operation)

        query += " ORDER BY 日期 DESC, id DESC"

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
        if filter_data.code:
            count_query += " AND 代码 = %s"
            count_params.append(filter_data.code)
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

        # 金额自动计算: 数量 * 价格
        computed_amount = trade_data.quantity * trade_data.price
        if abs(computed_amount - trade_data.amount) > 0.01:
            logger.warning(f"金额不一致: 传入{trade_data.amount}, 计算{computed_amount}, 使用计算值")
            trade_data.amount = computed_amount

        cursor.execute(
            f"""INSERT INTO {TRADE_TABLE}
               (账户, 持有人, 代码, 名称, 日期, 操作, 清仓次数, 持仓数量, 金额, 数量, 价格, 手续费,
                投资类型, 投资子类型, 币种, 备注)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (trade_data.account, trade_data.holder, trade_data.code, name,
             trade_data.date, trade_data.operation, 0, trade_data.quantity,
             trade_data.amount, trade_data.quantity, trade_data.price, trade_data.fee,
             trade_data.portfolio_type, trade_data.portfolio_subtype,
             currency, trade_data.remark or '')
        )
        conn.commit()
        new_id = cursor.lastrowid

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

        # 检查记录是否存在
        cursor.execute(f"SELECT id FROM {TRADE_TABLE} WHERE id = %s", (trade_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="交易记录不存在")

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

        # 金额处理: 如果数量和价格都有，重新计算金额
        if trade_data.quantity is not None and trade_data.price is not None:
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

        params.append(trade_id)
        query = f"UPDATE {TRADE_TABLE} SET {', '.join(update_fields)} WHERE id = %s"
        cursor.execute(query, params)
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

        cursor.execute(f"SELECT id FROM {TRADE_TABLE} WHERE id = %s", (trade_id,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="交易记录不存在")

        cursor.execute(f"DELETE FROM {TRADE_TABLE} WHERE id = %s", (trade_id,))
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
