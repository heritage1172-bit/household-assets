"""JWT 认证、权限管理和密码哈希模块。"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import HTTPException, Request
from jose import JWTError, jwt

from db.connection import get_db_connection

# JWT 配置
SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 1


# ---------------------- JWT 工具 ----------------------
def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """生成 JWT 访问令牌"""
    if not SECRET_KEY:
        raise HTTPException(status_code=500, detail="服务器配置错误：JWT密钥未设置")
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def get_current_username(request: Request) -> str:
    """从 JWT token 获取当前用户名"""
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=401, detail="未提供认证令牌")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="令牌解析失败")
        return username
    except JWTError:
        raise HTTPException(status_code=401, detail="无效的令牌")


def require_admin(request: Request) -> str:
    """验证当前用户是否为管理员，返回用户名"""
    username = get_current_username(request)
    role = get_user_role_from_db(username)
    if role != "admin":
        raise HTTPException(status_code=403, detail="无权访问：需要管理员权限")
    return username


# ---------------------- 权限工具 ----------------------
def get_user_role_from_db(username: str) -> str:
    """从数据库获取用户角色"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        query = "SELECT 角色 FROM users WHERE 用户 = %s LIMIT 1"
        cursor.execute(query, (username,))
        row = cursor.fetchone()
        if row:
            return row["角色"]
        return "member"
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def get_user_permissions(username: str) -> dict:
    """获取用户权限配置（简化版，仅返回角色类型）"""
    role = get_user_role_from_db(username)
    return {
        "type": "all" if role == "admin" else "restricted",
        "role": role,
    }


def build_permission_where(username: str, table_alias: str = "") -> tuple:
    """构建权限相关的 WHERE 条件片段和参数，返回 (sql_fragment, params)

    当前实现：非管理员也可以看到所有数据（不再按账户/持有人过滤）
    """
    return "", []


def get_effective_combinations(
    username: str,
    frontend_account: Optional[str] = None,
    frontend_holder: Optional[str] = None
) -> list:
    """获取当前请求下实际有效的组合列表（考虑前端筛选条件叠加）

    当前实现：返回空列表表示无特定限制
    """
    return []


def apply_coefficient_to_record(record: dict, username: str) -> dict:
    """对单条记录的金额字段应用系数

    当前实现：直接返回原记录，不再应用系数
    """
    return record


# ---------------------- 密码工具 ----------------------
_BCRYPT_MAX_BYTES = 72


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码与哈希密码是否匹配。

    bcrypt 4.1+ 对超过 72 字节的密码会抛出 ValueError；
    算法本身也仅使用前 72 字节，因此统一截断。
    """
    plain_bytes = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    hash_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(plain_bytes, hash_bytes)


def get_password_hash(password: str) -> str:
    """生成密码的 bcrypt 哈希值。"""
    plain_bytes = password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(plain_bytes, bcrypt.gensalt()).decode("utf-8")
