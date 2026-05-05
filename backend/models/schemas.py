"""Pydantic request/response models for API validation."""

from pydantic import BaseModel
from typing import Optional


class LoginModel(BaseModel):
    """登录请求模型，校验用户名和密码"""
    username: str
    password: str


class DateParam(BaseModel):
    """单日期参数模型，用于筛选指定日期的数据"""
    date: str  # 格式：YYYY-MM-DD
    portfolioType: Optional[str] = None  # 可选投资类型筛选（配置/交易）


class FilterParams(BaseModel):
    """多条件筛选模型，用于投资明细查询"""
    date: Optional[str] = None
    account: Optional[str] = None
    holder: Optional[str] = None
    code: Optional[str] = None
    name: Optional[str] = None
    portfolioType: Optional[str] = None


class AccountParam(BaseModel):
    """账户参数模型，用于按账户查询持有人"""
    account: str
    portfolioType: Optional[str] = None


class DateRangeParam(BaseModel):
    """日期范围参数模型，用于日收益统计"""
    start_date: str
    end_date: str
    portfolioType: Optional[str] = None


class PasswordChangeModel(BaseModel):
    """修改密码请求模型"""
    old_password: str
    new_password: str


class PermissionEntry(BaseModel):
    """权限配置条目"""
    account: str
    holder: str
    coefficient: float


class AdminUserCreate(BaseModel):
    """管理员创建用户请求模型"""
    username: str
    password: str
    role: str  # "admin" or "user"
    permissions: Optional[list] = None  # list of {account, holder, coefficient}


class AdminUserUpdate(BaseModel):
    """管理员更新用户请求模型"""
    password: Optional[str] = None
    role: Optional[str] = None
    permissions: Optional[list] = None
