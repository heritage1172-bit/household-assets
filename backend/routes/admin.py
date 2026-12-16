"""Admin endpoints — user management, access control."""

# Security note: All database queries in this module use parameterized %s placeholders.
# No user input is interpolated directly into SQL strings.

from typing import Dict, Any, List
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import (
    require_admin,
    get_password_hash,
    get_user_role_from_db,
)
from routes.auth import map_external_role
from models.schemas import AdminUserCreate, AdminUserUpdate, LoginLogFilter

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
        # 使用 users 表
        cursor.execute("SELECT 用户, 角色, 状态 FROM users ORDER BY 用户")
        users = cursor.fetchall()

        result = []
        for u in users:
            username = u["用户"]
            role = u.get("角色", "member")
            status = u.get("状态", "active")
            result.append({
                "username": username,
                "role": map_external_role(role),
                "status": status,
                "permissions_count": 0  # 简化权限模型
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
        cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s", (user_data.username,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="用户名已存在")

        # 插入用户
        hashed_password = get_password_hash(user_data.password)
        # 前端传 'user' 时映射到数据库的 'member' 角色
        db_role = "admin" if user_data.role == "admin" else "member"
        cursor.execute(
            "INSERT INTO users (用户, 密码, 角色, 状态) VALUES (%s, %s, %s, 'active')",
            (user_data.username, hashed_password, db_role)
        )
        conn.commit()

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
    current_admin = require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户是否存在，同时获取当前角色
        cursor.execute("SELECT 用户, 角色 FROM users WHERE 用户 = %s", (username,))
        user_row = cursor.fetchone()
        if not user_row:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 更新密码
        if user_data.password:
            hashed_password = get_password_hash(user_data.password)
            cursor.execute(
                "UPDATE users SET 密码 = %s WHERE 用户 = %s",
                (hashed_password, username)
            )
            conn.commit()

        # 更新角色
        if user_data.role:
            db_role = "admin" if user_data.role == "admin" else "member"
            cursor.execute(
                "UPDATE users SET 角色 = %s WHERE 用户 = %s",
                (db_role, username)
            )
            conn.commit()

        # 更新状态
        if user_data.status:
            if user_data.status == "disabled":
                if username == current_admin:
                    raise HTTPException(status_code=400, detail="不能禁用当前登录的管理员账号")
                # 检查目标账号是否为管理员（不允许禁用管理员）
                target_role = user_row.get("角色", "member")
                if target_role == "admin":
                    raise HTTPException(status_code=400, detail="不能禁用管理员账号")
            cursor.execute(
                "UPDATE users SET 状态 = %s WHERE 用户 = %s",
                (user_data.status, username)
            )
            conn.commit()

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
        cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s", (username,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="用户不存在")

        cursor.execute(
            "SELECT COUNT(*) AS binding_count FROM user_account_bindings WHERE 用户 = %s",
            (username,)
        )
        binding_row = cursor.fetchone()
        binding_count = binding_row.get("binding_count", 0) if binding_row else 0
        if binding_count:
            raise HTTPException(status_code=400, detail="该用户已用于账户比例计算，不能删除")

        cursor.execute("DELETE FROM users WHERE 用户 = %s", (username,))
        conn.commit()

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


@router.get("/api/admin/login-logs", summary="登录日志列表", description="分页查询登录日志（仅管理员）")
def list_login_logs(request: Request, username: str = None, page: int = 0, page_size: int = 20) -> Dict[str, Any]:
    """分页查询登录日志，支持按用户名筛选"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        where_clause = ""
        params = []
        if username:
            where_clause = "WHERE 用户 = %s"
            params.append(username)

        # 查询总数
        cursor.execute(f"SELECT COUNT(*) AS total FROM login_logs {where_clause}", params)
        total = cursor.fetchone()["total"]

        # 分页查询
        offset = page * page_size
        cursor.execute(
            f"SELECT id, 用户, 登录时间, IP地址, 浏览器信息, 登录结果 FROM login_logs {where_clause} ORDER BY 登录时间 DESC LIMIT %s OFFSET %s",
            params + [page_size, offset]
        )
        records = cursor.fetchall()

        # 格式化时间
        for r in records:
            if r.get("登录时间"):
                r["登录时间"] = r["登录时间"].strftime("%Y-%m-%d %H:%M:%S")

        return {
            "success": True,
            "code": 200,
            "message": "获取登录日志成功",
            "data": {
                "records": records,
                "total": total,
                "page": page,
                "page_size": page_size
            }
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.get("/api/admin/login-logs/{log_id}", summary="登录日志详情", description="获取单条登录日志详情（仅管理员）")
def get_login_log_detail(log_id: int, request: Request) -> Dict[str, Any]:
    """获取单条登录日志的完整详情"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT id, 用户, 登录时间, IP地址, 浏览器信息, 登录结果 FROM login_logs WHERE id = %s",
            (log_id,)
        )
        record = cursor.fetchone()
        if not record:
            raise HTTPException(status_code=404, detail="日志记录不存在")

        if record.get("登录时间"):
            record["登录时间"] = record["登录时间"].strftime("%Y-%m-%d %H:%M:%S")

        return {
            "success": True,
            "code": 200,
            "message": "获取日志详情成功",
            "data": record
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
