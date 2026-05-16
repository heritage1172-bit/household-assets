"""Authentication endpoints — login, user info, registration, password change."""

# Security note: All database queries in this module use parameterized %s placeholders.
# No user input is interpolated directly into SQL strings.

from datetime import timedelta
from typing import Dict, Any

from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import (
    ACCESS_TOKEN_EXPIRE_HOURS,
    create_access_token,
    get_current_username,
    get_user_permissions,
    get_password_hash,
    verify_password,
    require_admin,
)
from models.schemas import LoginModel, PasswordChangeModel
from middleware.security import limiter

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


def map_external_role(role: str) -> str:
    """Map database role to external API role label.

    'admin' -> 'admin'
    any other role -> 'user'
    """
    return "admin" if role == "admin" else "user"


# 速率限制：每IP每分钟最多5次尝试 (D-02)
@limiter.limit("5/minute")
@router.post("/api/login", summary="用户登录", description="验证用户名密码，返回JWT令牌")
def login(login_data: LoginModel, request: Request) -> Dict[str, Any]:
    """用户登录接口，验证账号密码后返回访问令牌"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 使用 users 表而不是 access_users
        query = "SELECT 用户, 密码, 角色 FROM users WHERE 用户 = %s LIMIT 1"
        cursor.execute(query, (login_data.username,))
        user = cursor.fetchone()

        if not user or not verify_password(login_data.password, user["密码"]):
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        access_token_expires = timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
        token = create_access_token(
            subject=login_data.username,
            expires_delta=access_token_expires
        )

        client_ip = request.client.host if hasattr(request, 'client') else '未知'
        user_role = user.get("角色", "member")

        logger.info(f"用户登录成功：{login_data.username}（IP：{client_ip}）")
        return {
            "success": True,
            "code": 200,
            "message": "登录成功",
            "data": {
                "token": token,
                "expires_in": int(access_token_expires.total_seconds()),
                "username": login_data.username,
                "role": map_external_role(user_role),
                "permissions": []
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("登录接口数据库连接已关闭")


@router.get("/api/me", summary="获取当前用户信息", description="返回当前登录用户的权限信息")
def get_current_user_info(request: Request) -> Dict[str, Any]:
    """获取当前登录用户信息"""
    username = get_current_username(request)
    perms = get_user_permissions(username)
    user_role = perms.get("role", "member")
    return {
        "success": True,
        "code": 200,
        "message": "获取用户信息成功",
        "data": {
            "username": username,
            "role": map_external_role(user_role),
            "permissions": []
        }
    }


@router.post("/api/register", summary="用户注册", description="创建新用户（仅管理员可用）")
def register(user_data: LoginModel, request: Request):
    """注册新用户，将密码加密后存储"""
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户名是否已存在
        cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s", (user_data.username,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="用户名已存在")

        hashed_password = get_password_hash(user_data.password)
        # 新用户默认角色为 member
        cursor.execute(
            "INSERT INTO users (用户, 密码, 角色) VALUES (%s, %s, %s)",
            (user_data.username, hashed_password, "member")
        )
        conn.commit()

        logger.info(f"新用户注册成功：{user_data.username}")
        return {
            "success": True,
            "code": 200,
            "message": "用户注册成功"
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# 速率限制：每IP每分钟最多5次尝试 (D-02)
@limiter.limit("5/minute")
@router.post("/api/change-password", summary="修改密码", description="验证旧密码后更新为新密码")
async def change_password(password_data: PasswordChangeModel, request: Request) -> Dict[str, Any]:
    """修改密码接口，需要验证旧密码正确性"""
    username = get_current_username(request)

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT 用户, 密码 FROM users WHERE 用户 = %s LIMIT 1", (username,))
        user = cursor.fetchone()

        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 验证旧密码（兼容明文密码升级）
        if len(user["密码"]) != 60:
            if user["密码"] != password_data.old_password:
                raise HTTPException(status_code=400, detail="旧密码不正确")
            hashed_old_password = get_password_hash(password_data.old_password)
        else:
            if not verify_password(password_data.old_password, user["密码"]):
                raise HTTPException(status_code=400, detail="旧密码不正确")
            hashed_old_password = user["密码"]

        hashed_new_password = get_password_hash(password_data.new_password)

        cursor.execute(
            "UPDATE users SET 密码 = %s WHERE 用户 = %s",
            (hashed_new_password, username)
        )
        conn.commit()

        logger.info(f"用户 {username} 密码修改成功")
        return {
            "success": True,
            "code": 200,
            "message": "密码修改成功，请重新登录"
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("修改密码接口数据库连接已关闭")


@router.post("/api/refresh", summary="刷新访问令牌", description="使用当前有效令牌换取新令牌")
def refresh_token(request: Request) -> Dict[str, Any]:
    """使用当前有效令牌换取新的访问令牌"""
    username = get_current_username(request)
    access_token_expires = timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    new_token = create_access_token(
        subject=username,
        expires_delta=access_token_expires
    )

    logger.info(f"用户令牌刷新成功：{username}")
    return {
        "success": True,
        "code": 200,
        "message": "令牌刷新成功",
        "data": {
            "token": new_token,
            "expires_in": int(access_token_expires.total_seconds())
        }
    }
