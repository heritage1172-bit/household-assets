"""JWT 认证、权限管理和密码哈希模块。"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request
from jose import JWTError, jwt
from passlib.context import CryptContext


# JWT 配置
SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 1

# 密码哈希上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ---------------------- 权限配置 ----------------------
USER_PERMISSIONS = {
    "damo": {
        "type": "all",
        "description": "管理员，查看所有数据"
    },
    "huxf": {
        "type": "restricted",
        "allowed_combinations": [
            {"account": "富途证券", "holder": "胡向方", "coefficient": 1.0},
            {"account": "华宝证券", "holder": "张虹", "coefficient": 0.25}
        ],
        "description": "受限用户，只能查看指定组合"
    }
}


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
    perms = get_user_permissions(username)
    if perms.get("type") != "all":
        raise HTTPException(status_code=403, detail="无权访问：需要管理员权限")
    return username


# ---------------------- 权限工具 ----------------------
def get_user_permissions(username: str) -> dict:
    """获取用户权限配置"""
    return USER_PERMISSIONS.get(username, {"type": "none"})


def build_permission_where(username: str, table_alias: str = "") -> tuple:
    """构建权限相关的 WHERE 条件片段和参数，返回 (sql_fragment, params)"""
    prefix = f"{table_alias}." if table_alias else ""
    perms = get_user_permissions(username)

    if perms["type"] == "all":
        return "", []

    if perms["type"] == "restricted":
        conditions = []
        params = []
        for combo in perms["allowed_combinations"]:
            conditions.append(f"({prefix}账户 = %s AND {prefix}持有人 = %s)")
            params.extend([combo["account"], combo["holder"]])
        return f" AND ({' OR '.join(conditions)})", params

    # 无权限用户，返回永假条件
    return " AND 1=0", []


def get_effective_combinations(
    username: str,
    frontend_account: Optional[str] = None,
    frontend_holder: Optional[str] = None
) -> list:
    """获取当前请求下实际有效的组合列表（考虑前端筛选条件叠加）"""
    perms = get_user_permissions(username)
    if perms["type"] == "all":
        return []

    if perms["type"] == "restricted":
        effective = []
        for combo in perms["allowed_combinations"]:
            if frontend_account and combo["account"] != frontend_account:
                continue
            if frontend_holder and combo["holder"] != frontend_holder:
                continue
            effective.append(combo)
        return effective

    return []


def apply_coefficient_to_record(record: dict, username: str) -> dict:
    """对单条记录的金额字段应用系数"""
    perms = get_user_permissions(username)
    if perms["type"] == "all":
        return record

    if perms["type"] == "restricted":
        account = record.get("账户")
        holder = record.get("持有人")
        for combo in perms["allowed_combinations"]:
            if combo["account"] == account and combo["holder"] == holder:
                coeff = combo["coefficient"]
                if coeff != 1.0:
                    new_record = dict(record)
                    for field in ["计算金额", "累计收益", "日收益"]:
                        if field in new_record and new_record[field] is not None:
                            try:
                                new_record[field] = float(new_record[field]) * coeff
                            except (ValueError, TypeError):
                                pass
                    return new_record
                break
    return record


# ---------------------- 密码工具 ----------------------
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码与哈希密码是否匹配"""
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """生成密码的哈希值（用于用户注册时存储）"""
    return pwd_context.hash(password)
