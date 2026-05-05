"""Admin endpoints — user management, access control."""

# Security note: All database queries in this module use parameterized %s placeholders.
# No user input is interpolated directly into SQL strings.

from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import require_admin, get_password_hash, get_user_permissions, USER_PERMISSIONS
from models.schemas import AdminUserCreate, AdminUserUpdate

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/admin/users", summary="列出所有用户", description="获取所有用户信息（仅管理员）")
def list_users(request: Request) -> Dict[str, Any]:
    """列出所有用户"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT 账号 FROM access_users ORDER BY 账号")
        users = cursor.fetchall()

        result = []
        for u in users:
            username = u["账号"]
            perms = get_user_permissions(username)
            perm_count = len(perms.get("allowed_combinations", []))
            result.append({
                "username": username,
                "role": "admin" if perms.get("type") == "all" else "user",
                "permissions_count": perm_count
            })

        return {
            "success": True,
            "code": 200,
            "message": "获取用户列表成功",
            "data": result
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/admin/users", summary="创建用户", description="创建新用户并设置权限（仅管理员）")
def create_user(user_data: AdminUserCreate, request: Request) -> Dict[str, Any]:
    """创建新用户"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户名是否已存在
        cursor.execute("SELECT 账号 FROM access_users WHERE 账号 = %s", (user_data.username,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="用户名已存在")

        # 插入用户
        hashed_password = get_password_hash(user_data.password)
        cursor.execute(
            "INSERT INTO access_users (账号, 密码) VALUES (%s, %s)",
            (user_data.username, hashed_password)
        )
        conn.commit()

        # 更新内存中的权限配置
        if user_data.role == "admin":
            USER_PERMISSIONS[user_data.username] = {
                "type": "all",
                "description": f"管理员 {user_data.username}"
            }
        else:
            combos = []
            if user_data.permissions:
                for p in user_data.permissions:
                    combos.append({
                        "account": p.get("account", ""),
                        "holder": p.get("holder", ""),
                        "coefficient": float(p.get("coefficient", 1.0))
                    })
            USER_PERMISSIONS[user_data.username] = {
                "type": "restricted",
                "allowed_combinations": combos,
                "description": f"用户 {user_data.username}"
            }

        logger.info(f"管理员创建用户成功：{user_data.username}")
        return {
            "success": True,
            "code": 200,
            "message": "用户创建成功"
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.put("/api/admin/users/{username}", summary="更新用户", description="更新用户信息、密码或权限（仅管理员）")
def update_user(username: str, user_data: AdminUserUpdate, request: Request) -> Dict[str, Any]:
    """更新用户"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户是否存在
        cursor.execute("SELECT 账号 FROM access_users WHERE 账号 = %s", (username,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="用户不存在")

        # 更新密码
        if user_data.password:
            hashed_password = get_password_hash(user_data.password)
            cursor.execute(
                "UPDATE access_users SET 密码 = %s WHERE 账号 = %s",
                (hashed_password, username)
            )
            conn.commit()

        # 更新内存中的权限配置
        if user_data.role or user_data.permissions is not None:
            if user_data.role == "admin":
                USER_PERMISSIONS[username] = {
                    "type": "all",
                    "description": f"管理员 {username}"
                }
            elif user_data.role == "user" or user_data.permissions is not None:
                combos = []
                if user_data.permissions:
                    for p in user_data.permissions:
                        combos.append({
                            "account": p.get("account", ""),
                            "holder": p.get("holder", ""),
                            "coefficient": float(p.get("coefficient", 1.0))
                        })
                USER_PERMISSIONS[username] = {
                    "type": "restricted",
                    "allowed_combinations": combos,
                    "description": f"用户 {username}"
                }

        logger.info(f"管理员更新用户成功：{username}")
        return {
            "success": True,
            "code": 200,
            "message": "用户更新成功"
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.delete("/api/admin/users/{username}", summary="删除用户", description="删除用户（仅管理员，不能删除自己）")
def delete_user(username: str, request: Request) -> Dict[str, Any]:
    """删除用户"""
    current_admin = require_admin(request)

    if username == current_admin:
        raise HTTPException(status_code=400, detail="不能删除当前登录的管理员账号")

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户是否存在
        cursor.execute("SELECT 账号 FROM access_users WHERE 账号 = %s", (username,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="用户不存在")

        cursor.execute("DELETE FROM access_users WHERE 账号 = %s", (username,))
        conn.commit()

        # 从内存权限中移除
        if username in USER_PERMISSIONS:
            del USER_PERMISSIONS[username]

        logger.info(f"管理员删除用户成功：{username}")
        return {
            "success": True,
            "code": 200,
            "message": "用户删除成功"
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()