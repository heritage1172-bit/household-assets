"""Pydantic request/response models for API validation."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from typing import Optional


class LoginModel(BaseModel):
    """登录请求模型，校验用户名和密码"""
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)


class DateParam(BaseModel):
    """单日期参数模型，用于筛选指定日期的数据"""
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    portfolioType: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class FilterParams(BaseModel):
    """多条件筛选模型，用于投资明细查询"""
    date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    portfolioType: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class DetailFilterParams(BaseModel):
    """明细查询筛选模型，用于历史快照明细和候选项联动"""
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)
    page: int = Field(1, ge=1)
    pageSize: int = Field(100, ge=1, le=500)
    sortField: str = Field("日期", max_length=50)
    sortDirection: str = Field("desc", pattern=r"^(asc|desc)$")


class AccountParam(BaseModel):
    """账户参数模型，用于按账户查询持有人"""
    account: str = Field(..., min_length=1, max_length=100)
    portfolioType: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)


class DateRangeParam(BaseModel):
    """日期范围参数模型，用于日收益统计"""
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    portfolioType: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class PasswordChangeModel(BaseModel):
    """修改密码请求模型"""
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class PermissionEntry(BaseModel):
    """权限配置条目"""
    account: str = Field(..., min_length=1, max_length=100)
    holder: str = Field(..., min_length=1, max_length=100)
    coefficient: float = Field(..., ge=0.0, le=1.0)


class AdminUserCreate(BaseModel):
    """管理员创建用户请求模型"""
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    role: str = Field(..., pattern=r"^(admin|user)$")
    permissions: Optional[list] = None  # list of {account, holder, coefficient}


class AdminUserUpdate(BaseModel):
    """管理员更新用户请求模型"""
    password: Optional[str] = Field(None, min_length=8, max_length=128)
    role: Optional[str] = Field(None, pattern=r"^(admin|user)$")
    permissions: Optional[list] = None


# ---------------------- 交易记录模型 ----------------------

class TradeRecordCreate(BaseModel):
    """新增交易记录请求模型"""
    account: str = Field(..., min_length=1, max_length=100, description="账户")
    holder: str = Field(..., min_length=1, max_length=100, description="持有人")
    code: str = Field(..., min_length=1, max_length=50, description="代码")
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="日期")
    operation: str = Field(..., pattern=r"^(买入|卖出|红利再投|现金分红)$", description="操作")
    amount: float = Field(..., ge=0, description="金额")
    quantity: float = Field(..., ge=0, description="数量")
    price: float = Field(..., ge=0, description="价格")
    fee: float = Field(default=0.0, ge=0, description="手续费")
    portfolio_type: str = Field(..., pattern=r"^(配置|交易)$", description="投资类型")
    portfolio_subtype: str = Field(..., min_length=1, max_length=50, description="投资子类型")
    remark: Optional[str] = Field(None, max_length=500, description="备注")

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class TradeRecordUpdate(BaseModel):
    """更新交易记录请求模型（所有字段可选）"""
    account: Optional[str] = Field(None, min_length=1, max_length=100)
    holder: Optional[str] = Field(None, min_length=1, max_length=100)
    code: Optional[str] = Field(None, min_length=1, max_length=50)
    date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    operation: Optional[str] = Field(None, pattern=r"^(买入|卖出|红利再投|现金分红)$")
    amount: Optional[float] = Field(None, ge=0)
    quantity: Optional[float] = Field(None, ge=0)
    price: Optional[float] = Field(None, ge=0)
    fee: Optional[float] = Field(None, ge=0)
    portfolio_type: Optional[str] = Field(None, pattern=r"^(配置|交易)$")
    portfolio_subtype: Optional[str] = Field(None, min_length=1, max_length=50)
    remark: Optional[str] = Field(None, max_length=500)

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class TradeRecordFilter(BaseModel):
    """交易记录筛选模型"""
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    operation: Optional[str] = Field(None, pattern=r"^(买入|卖出|红利再投|现金分红)$")
    limit: Optional[int] = Field(None, ge=1, le=500)
    offset: Optional[int] = Field(None, ge=0)

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v
