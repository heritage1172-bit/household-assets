"""User-account binding endpoints — ratio configuration per user/account/holder."""

from datetime import date as date_type
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from auth.jwt import require_admin, get_current_username
from db.connection import get_db_connection
from models.schemas import (
    UserAccountBindingCreate,
    UserAccountBindingUpdate,
    UserAccountBindingFilter,
)

import logging

logger = logging.getLogger(__name__)
router = APIRouter()

RATIO_COLUMNS = ["用户", "账户", "持有人", "持有比例", "生效日期", "失效日期"]


def _get_prev_trading_day(cursor, date_str: str) -> Optional[str]:
    """Get the previous common trading day before date_str from market_calendar."""
    cursor.execute(
        "SELECT MAX(日期) AS prev_date FROM market_calendar WHERE 日期 < %s",
        (date_str,),
    )
    row = cursor.fetchone()
    if not row or not row.get("prev_date"):
        return None
    val = row["prev_date"]
    return val.isoformat() if hasattr(val, "isoformat") else str(val)


def _bindings_to_response(rows: List[Dict]) -> List[Dict]:
    """Convert DB rows to API response format."""
    result = []
    for r in rows:
        end_date_val = r["失效日期"]
        if end_date_val is not None:
            end_date_val = end_date_val.isoformat() if hasattr(end_date_val, "isoformat") else str(end_date_val)
        result.append({
            "username": r["用户"],
            "account": r["账户"],
            "holder": r["持有人"],
            "ratio": float(r["持有比例"]),
            "start_date": r["生效日期"].isoformat() if hasattr(r["生效日期"], "isoformat") else str(r["生效日期"]),
            "end_date": end_date_val,
        })
    return result


@router.get("/api/admin/bindings", summary="列出用户账户绑定")
def list_bindings(
    request: Request,
    account: Optional[str] = None,
    holder: Optional[str] = None,
    username: Optional[str] = None,
) -> Dict[str, Any]:
    """List all user-account bindings, optionally filtered."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        conditions = []
        params: List[Any] = []
        if account:
            conditions.append("b.账户 = %s")
            params.append(account)
        if holder:
            conditions.append("b.持有人 = %s")
            params.append(holder)
        if username:
            conditions.append("b.用户 = %s")
            params.append(username)

        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = (
            "SELECT b.用户, b.账户, b.持有人, b.持有比例, b.生效日期, b.失效日期 "
            "FROM user_account_bindings b" + where + " ORDER BY b.账户, b.持有人, b.生效日期 DESC, b.用户"
        )
        cursor.execute(sql, params)
        rows = cursor.fetchall()

        return {
            "success": True,
            "code": 200,
            "message": "获取绑定列表成功",
            "data": _bindings_to_response(rows),
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/bindings", summary="创建用户账户绑定")
def create_binding(binding: UserAccountBindingCreate, request: Request) -> Dict[str, Any]:
    """Create a new user-account binding."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Check user exists
        cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s", (binding.username,))
        if not cursor.fetchone():
            raise HTTPException(status_code=400, detail=f"用户 {binding.username} 不存在")

        # Close previous ongoing bindings for this account+holder
        prev_trading_day = _get_prev_trading_day(cursor, binding.start_date)
        if prev_trading_day:
            cursor.execute(
                "UPDATE user_account_bindings SET 失效日期 = %s "
                "WHERE 账户 = %s AND 持有人 = %s AND 失效日期 IS NULL AND 生效日期 < %s",
                (prev_trading_day, binding.account, binding.holder, binding.start_date),
            )

        end_param = binding.end_date if binding.end_date else None
        ratio_decimal = Decimal(str(binding.ratio))
        cursor.execute(
            "INSERT INTO user_account_bindings (用户, 账户, 持有人, 持有比例, 生效日期, 失效日期) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (binding.username, binding.account, binding.holder, ratio_decimal,
             binding.start_date, end_param),
        )
        conn.commit()

        logger.info(f"创建绑定成功：{binding.username} -> {binding.account}/{binding.holder} = {binding.ratio*100:.1f}%")
        return {"success": True, "code": 200, "message": "绑定创建成功"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.put("/api/admin/bindings/{username}/{account}/{holder}/{start_date}", summary="更新用户账户绑定")
def update_binding(
    username: str, account: str, holder: str, start_date: str,
    binding: UserAccountBindingUpdate, request: Request,
) -> Dict[str, Any]:
    """Update a user-account binding ratio or dates."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Fetch existing binding
        cursor.execute(
            "SELECT * FROM user_account_bindings WHERE 用户 = %s AND 账户 = %s AND 持有人 = %s AND 生效日期 = %s",
            (username, account, holder, start_date),
        )
        existing = cursor.fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="绑定记录不存在")

        new_ratio = binding.ratio if binding.ratio is not None else float(existing["持有比例"])
        new_start = binding.start_date if binding.start_date else start_date
        new_end = binding.end_date if hasattr(binding, 'end_date') and binding.end_date is not None else existing.get("失效日期")

        ratio_decimal = Decimal(str(new_ratio))
        end_param = new_end.isoformat() if new_end and hasattr(new_end, "isoformat") else (str(new_end) if new_end else None)

        cursor.execute(
            "UPDATE user_account_bindings SET 持有比例 = %s, 生效日期 = %s, 失效日期 = %s "
            "WHERE 用户 = %s AND 账户 = %s AND 持有人 = %s AND 生效日期 = %s",
            (ratio_decimal, new_start, end_param, username, account, holder, start_date),
        )
        conn.commit()

        logger.info(f"更新绑定成功：{username} -> {account}/{holder} = {new_ratio*100:.1f}%")
        return {"success": True, "code": 200, "message": "绑定更新成功"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/bindings/group/{account}/{holder}/{start_date}", summary="删除账户计算比例组")
def delete_binding_group(
    account: str, holder: str, start_date: str, request: Request,
) -> Dict[str, Any]:
    """Delete all bindings in a group and restore previously-closed bindings."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        prev_trading_day = _get_prev_trading_day(cursor, start_date)

        # Delete all bindings in this group
        cursor.execute(
            "DELETE FROM user_account_bindings WHERE 账户 = %s AND 持有人 = %s AND 生效日期 = %s",
            (account, holder, start_date),
        )
        deleted_count = cursor.rowcount
        if deleted_count == 0:
            raise HTTPException(status_code=404, detail="绑定组不存在")

        if prev_trading_day:
            # Find the earliest start_date among remaining bindings after the deleted group
            cursor.execute(
                "SELECT MIN(生效日期) AS earliest FROM user_account_bindings "
                "WHERE 账户 = %s AND 持有人 = %s AND 生效日期 > %s",
                (account, holder, start_date),
            )
            row = cursor.fetchone()
            earliest = row["earliest"] if row else None

            if earliest:
                earliest_str = earliest.isoformat() if hasattr(earliest, "isoformat") else str(earliest)
                new_end = _get_prev_trading_day(cursor, earliest_str)
                cursor.execute(
                    "UPDATE user_account_bindings SET 失效日期 = %s "
                    "WHERE 账户 = %s AND 持有人 = %s AND 失效日期 = %s",
                    (new_end, account, holder, prev_trading_day),
                )
            else:
                # No remaining groups after this one — restore to NULL (ongoing)
                cursor.execute(
                    "UPDATE user_account_bindings SET 失效日期 = NULL "
                    "WHERE 账户 = %s AND 持有人 = %s AND 失效日期 = %s",
                    (account, holder, prev_trading_day),
                )

        conn.commit()
        logger.info(f"删除绑定组成功：{account}/{holder}/{start_date}，共 {deleted_count} 条")
        return {"success": True, "code": 200, "message": f"删除成功，共 {deleted_count} 条绑定"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/bindings/{username}/{account}/{holder}/{start_date}", summary="删除用户账户绑定")
def delete_binding(
    username: str, account: str, holder: str, start_date: str, request: Request,
) -> Dict[str, Any]:
    """Delete a user-account binding."""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "DELETE FROM user_account_bindings WHERE 用户 = %s AND 账户 = %s AND 持有人 = %s AND 生效日期 = %s",
            (username, account, holder, start_date),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="绑定记录不存在")
        conn.commit()

        logger.info(f"删除绑定成功：{username} -> {account}/{holder}/{start_date}")
        return {"success": True, "code": 200, "message": "绑定删除成功"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/bindings/batch", summary="批量保存用户账户绑定")
def batch_save_bindings(payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
    """Batch save bindings for a given account+holder+date_range combination.

    Payload: {account, holder, start_date, end_date?, bindings: [{username, ratio}, ...]}
    Validates that sum of ratios == 100%.
    """
    require_admin(request)

    account = payload.get("account", "").strip()
    holder = payload.get("holder", "").strip()
    start_date = payload.get("start_date", "").strip()
    end_date = (payload.get("end_date") or "").strip() or None
    bindings_list = payload.get("bindings", [])

    if not account or not holder or not start_date:
        raise HTTPException(status_code=400, detail="账户、持有人、生效日期不能为空")
    if not bindings_list:
        raise HTTPException(status_code=400, detail="绑定列表不能为空")

    # Validate each binding
    seen_users = set()
    for b in bindings_list:
        username = b.get("username", "").strip()
        ratio = b.get("ratio")
        if not username:
            raise HTTPException(status_code=400, detail="用户名不能为空")
        if username in seen_users:
            raise HTTPException(status_code=400, detail=f"用户 {username} 重复")
        seen_users.add(username)
        if ratio is None or not isinstance(ratio, (int, float)):
            raise HTTPException(status_code=400, detail=f"用户 {username} 的比例无效")
        if ratio <= 0 or ratio > 1:
            raise HTTPException(status_code=400, detail=f"用户 {username} 的比例须在 0-1 之间")

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Verify all users exist
        for b in bindings_list:
            cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s", (b["username"],))
            if not cursor.fetchone():
                raise HTTPException(status_code=400, detail=f"用户 {b['username']} 不存在")

        # Close previous ongoing bindings for this account+holder
        prev_trading_day = _get_prev_trading_day(cursor, start_date)
        if prev_trading_day:
            cursor.execute(
                "UPDATE user_account_bindings SET 失效日期 = %s "
                "WHERE 账户 = %s AND 持有人 = %s AND 失效日期 IS NULL AND 生效日期 < %s",
                (prev_trading_day, account, holder, start_date),
            )

        # Delete existing bindings for this account+holder+date combo
        end_cond = "失效日期 IS NULL" if end_date is None else "失效日期 = %s"
        params: List[Any] = [account, holder, start_date]
        if end_date is not None:
            params.append(end_date)
        cursor.execute(
            "DELETE FROM user_account_bindings WHERE 账户 = %s AND 持有人 = %s AND 生效日期 = %s AND " + end_cond,
            params,
        )

        # Insert new bindings
        for b in bindings_list:
            ratio_decimal = Decimal(str(b["ratio"]))
            cursor.execute(
                "INSERT INTO user_account_bindings (用户, 账户, 持有人, 持有比例, 生效日期, 失效日期) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (b["username"], account, holder, ratio_decimal, start_date, end_date),
            )

        conn.commit()
        logger.info(f"批量保存绑定成功：{account}/{holder} ({start_date}~{end_date or '至今'}), 共 {len(bindings_list)} 条")
        return {"success": True, "code": 200, "message": f"批量保存成功，共 {len(bindings_list)} 条绑定"}
    except HTTPException:
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/bindings/my-ratios", summary="获取当前用户的持有比例")
def get_my_ratios(request: Request, date: Optional[str] = None) -> Dict[str, Any]:
    """Get the current user's ratio bindings for a given date (default: today)."""
    username = get_current_username(request)
    query_date = date or date_type.today().isoformat()

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT 账户, 持有人, 持有比例 FROM user_account_bindings "
            "WHERE 用户 = %s AND 生效日期 <= %s AND (失效日期 IS NULL OR 失效日期 >= %s) "
            "ORDER BY 账户, 持有人",
            (username, query_date, query_date),
        )
        rows = cursor.fetchall()

        result = {}
        for r in rows:
            key = f"{r['账户']}|{r['持有人']}"
            result[key] = float(r["持有比例"])

        return {"success": True, "code": 200, "data": result}
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
