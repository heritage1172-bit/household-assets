"""后台资产账户管理端点。"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

from auth.jwt import require_admin
from db.connection import get_db_connection
from models.schemas import AssetAccountUpdate


logger = logging.getLogger(__name__)
router = APIRouter()


def _serialize_account(row: Dict[str, Any]) -> Dict[str, Any]:
    """将数据库行转换为前端使用的账户结构。"""
    return {
        "id": row["id"],
        "账户": row.get("账户") or "",
        "持有人": row.get("持有人") or "",
        "类型": row.get("类型") or "",
        "是否境外": bool(row.get("是否境外")),
        "is_active": True if row.get("is_active") is None else bool(row.get("is_active")),
    }


@router.get("/api/admin/asset-accounts", summary="获取资产账户列表")
def list_asset_accounts(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, 账户, 持有人, 类型, 是否境外, is_active "
            "FROM asset_accounts ORDER BY 账户, 持有人"
        )
        accounts = [_serialize_account(row) for row in cursor.fetchall()]
        return {
            "success": True,
            "code": 200,
            "message": "获取资产账户列表成功",
            "data": accounts,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("获取资产账户列表失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="获取资产账户列表失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@router.patch("/api/admin/asset-accounts/{account_id}", summary="更新资产账户状态")
def update_asset_account(
    account_id: int,
    payload: AssetAccountUpdate,
    request: Request,
) -> Dict[str, Any]:
    require_admin(request)
    assignments = []
    params = []
    if payload.overseas is not None:
        assignments.append("是否境外 = %s")
        params.append(1 if payload.overseas else 0)
    if payload.is_active is not None:
        assignments.append("is_active = %s")
        params.append(1 if payload.is_active else 0)
    if not assignments:
        raise HTTPException(status_code=400, detail="至少提供一个需要修改的字段")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            f"UPDATE asset_accounts SET {', '.join(assignments)} WHERE id = %s",
            tuple(params + [account_id]),
        )
        conn.commit()
        cursor.execute(
            "SELECT id, 账户, 持有人, 类型, 是否境外, is_active "
            "FROM asset_accounts WHERE id = %s",
            (account_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="资产账户不存在")
        return {
            "success": True,
            "code": 200,
            "message": "资产账户更新成功",
            "data": _serialize_account(row),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("更新资产账户失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="更新资产账户失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
