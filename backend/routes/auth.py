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
    decode_token,
)
from models.schemas import LoginModel, PasswordChangeModel, SelfPasswordChangeModel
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

        # 获取客户端信息
        client_ip = request.client.host if hasattr(request, 'client') else '未知'
        user_agent = request.headers.get('user-agent', '')[:500] if hasattr(request, 'headers') else ''

        # 使用 users 表而不是 access_users
        query = "SELECT 用户, 密码, 角色, 状态, token, token_version FROM users WHERE 用户 = %s LIMIT 1"
        cursor.execute(query, (login_data.username,))
        user = cursor.fetchone()

        if not user:
            # 记录登录失败日志：账号不存在
            try:
                cursor.execute(
                    "INSERT INTO login_logs (用户, 登录时间, IP地址, 浏览器信息, 登录结果) VALUES (%s, NOW(), %s, %s, %s)",
                    (login_data.username, client_ip, user_agent, "失败（账号不存在）")
                )
                conn.commit()
            except Exception:
                pass
            raise HTTPException(status_code=401, detail="账号或密码错误，请重新输入")

        if not verify_password(login_data.password, user["密码"]):
            # 记录登录失败日志：密码错误
            try:
                cursor.execute(
                    "INSERT INTO login_logs (用户, 登录时间, IP地址, 浏览器信息, 登录结果) VALUES (%s, NOW(), %s, %s, %s)",
                    (login_data.username, client_ip, user_agent, "失败（密码错误）")
                )
                conn.commit()
            except Exception:
                pass
            raise HTTPException(status_code=401, detail="账号或密码错误，请重新输入")

        # 检查账号是否被禁用
        if user.get("状态") == "disabled":
            try:
                cursor.execute(
                    "INSERT INTO login_logs (用户, 登录时间, IP地址, 浏览器信息, 登录结果) VALUES (%s, NOW(), %s, %s, %s)",
                    (login_data.username, client_ip, user_agent, "失败（已禁用）")
                )
                conn.commit()
            except Exception:
                pass
            raise HTTPException(status_code=403, detail="账号已被禁用，请联系管理员")

        # 检查是否有活跃会话
        current_version = user.get("token_version") or 0
        existing_token = user.get("token")
        has_active_session = False
        if existing_token:
            existing_payload = decode_token(existing_token)
            if existing_payload:
                has_active_session = True

        # 非强制登录且存在活跃会话 → 返回冲突提示，让用户选择
        if has_active_session and not login_data.force:
            return {
                "success": False,
                "code": 409,
                "message": "该账号已在其他设备登录，是否踢出并登录？",
                "data": {}
            }

        # 递增 token_version（强制登录或首次登录时踢掉旧会话）
        new_version = current_version + 1
        if has_active_session:
            logger.info(f"用户 {login_data.username} 强制登录，旧会话被踢出（版本 {current_version} → {new_version}）")

        access_token_expires = timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
        user_role = user.get("角色", "member")

        token = create_access_token(
            subject=login_data.username,
            expires_delta=access_token_expires,
            role=user_role,
            token_version=new_version
        )

        # 存储 token 和版本号到数据库（用于并发登录检测和踢人）
        cursor.execute(
            "UPDATE users SET token = %s, token_version = %s WHERE 用户 = %s",
            (token, new_version, login_data.username)
        )
        conn.commit()

        # 强制登录时清除角色缓存，确保旧会话立即失效
        if has_active_session:
            from auth.jwt import _role_cache
            _role_cache.pop(login_data.username, None)

        # 记录登录成功日志
        try:
            cursor.execute(
                "INSERT INTO login_logs (用户, 登录时间, IP地址, 浏览器信息, 登录结果) VALUES (%s, NOW(), %s, %s, %s)",
                (login_data.username, client_ip, user_agent, "成功")
            )
            conn.commit()
        except Exception:
            pass  # 日志记录失败不影响主流程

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


@router.post("/api/me/password", summary="修改自己的密码", description="当前登录用户直接修改自己的密码（无需旧密码）")
def change_self_password(password_data: SelfPasswordChangeModel, request: Request) -> Dict[str, Any]:
    """修改自己的密码，无需验证旧密码"""
    username = get_current_username(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT 用户 FROM users WHERE 用户 = %s LIMIT 1", (username,))
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="用户不存在")

        hashed_password = get_password_hash(password_data.new_password)
        cursor.execute("UPDATE users SET 密码 = %s WHERE 用户 = %s", (hashed_password, username))
        conn.commit()

        logger.info(f"用户自行修改密码成功：{username}")
        return {"success": True, "code": 200, "message": "密码修改成功"}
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
    # 从当前 token 中提取角色和版本号（若存在），保持信息不丢失
    jwt_payload = getattr(request.state, 'jwt_payload', {})
    current_role = jwt_payload.get('role')
    current_version = jwt_payload.get('ver', 0)
    access_token_expires = timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    new_token = create_access_token(
        subject=username,
        expires_delta=access_token_expires,
        role=current_role,
        token_version=current_version
    )

    # 更新数据库中的 token（保持并发登录检测准确）
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET token = %s WHERE 用户 = %s", (new_token, username))
        conn.commit()
    except Exception as e:
        logger.error(f"刷新令牌失败（{username}）：{e}", exc_info=True)
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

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


@router.post("/api/logout", summary="退出登录", description="清除服务端会话，允许其他设备登录")
def logout(request: Request) -> Dict[str, Any]:
    """退出登录，递增 token_version 使当前令牌失效"""
    username = get_current_username(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET token = NULL, token_version = token_version + 1 WHERE 用户 = %s",
            (username,)
        )
        conn.commit()
        # 清除角色缓存，使下次登录时重新获取
        from auth.jwt import _role_cache
        _role_cache.pop(username, None)
        logger.info(f"用户退出登录：{username}")
    except Exception as e:
        logger.error(f"退出登录失败（{username}）：{e}", exc_info=True)
        pass
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

    return {
        "success": True,
        "code": 200,
        "message": "已退出登录"
    }
