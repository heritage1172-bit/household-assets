"""Pydantic request/response models for API validation."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Optional


class LoginModel(BaseModel):
    """登录请求模型，校验用户名和密码"""
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    force: bool = Field(False, description="是否强制登录（踢出其他设备的活跃会话）")


class DateParam(BaseModel):
    """单日期参数模型，用于筛选指定日期的数据"""
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)
    currencyFilter: Optional[str] = Field(None, max_length=50)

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
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)
    currencyFilter: Optional[str] = Field(None, max_length=50)
    excludeShortDebt: Optional[bool] = Field(False, description="是否排除短债类资产（默认False=包含所有资产）")

    @field_validator("date", "start_date", "end_date")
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
    keyword: Optional[str] = Field(None, max_length=200, description="关键词搜索(模糊匹配代码和名称)")
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field("人民币", max_length=50)
    page: int = Field(1, ge=1)
    pageSize: int = Field(100, ge=1, le=500)
    sortField: str = Field("日期", max_length=50)
    sortDirection: str = Field("desc", pattern=r"^(asc|desc)$")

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


class AccountParam(BaseModel):
    """账户参数模型，用于按账户查询持有人"""
    account: str = Field(..., min_length=1, max_length=100)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)


class HolderParam(BaseModel):
    """持有人参数模型，用于按持有人查询账户"""
    holder: str = Field(..., min_length=1, max_length=100)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)


class DateRangeParam(BaseModel):
    """日期范围参数模型，用于日收益统计"""
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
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


class SelfPasswordChangeModel(BaseModel):
    """修改自己的密码（无需旧密码）"""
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
    status: Optional[str] = Field(None, pattern=r"^(active|disabled)$")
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
    quantity: Optional[float] = Field(None, ge=0, description="数量")
    price: Optional[float] = Field(None, ge=0, description="价格")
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
    name: Optional[str] = Field(None, max_length=200)
    keyword: Optional[str] = Field(None, max_length=200, description="关键词搜索(模糊匹配代码和名称)")
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    operation: Optional[str] = Field(None, pattern=r"^(买入|卖出|红利再投|现金分红)$")
    limit: Optional[int] = Field(None, ge=1, le=500)
    offset: Optional[int] = Field(None, ge=0)
    sort_field: Optional[str] = Field(None, max_length=50)
    sort_order: Optional[str] = Field(None, pattern=r"^(asc|desc)$")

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


class AssetCodeCreate(BaseModel):
    """新增资产代码映射请求模型"""
    model_config = {"populate_by_name": True}

    code: str = Field(..., min_length=1, max_length=50, alias="代码", description="代码")
    name: str = Field(..., min_length=1, max_length=200, alias="名称", description="名称")
    ts_code: Optional[str] = Field(None, max_length=50, alias="TS代码")
    ts_category: Optional[str] = Field(None, max_length=100, alias="TS类别")
    ak_code: Optional[str] = Field(None, max_length=50, alias="AK代码")
    ak_category: Optional[str] = Field(None, max_length=100, alias="AK类别")
    asset_major: Optional[str] = Field(None, max_length=100, alias="资产大类")
    asset_minor: Optional[str] = Field(None, max_length=100, alias="资产小类")
    asset_detail: Optional[str] = Field(None, max_length=100, alias="资产细分")
    asset_region: Optional[str] = Field(None, max_length=100, alias="资产地区")
    asset_form: Optional[str] = Field(None, max_length=100, alias="资产形态")
    asset_allocation: Optional[str] = Field(None, max_length=100, alias="资产配置")
    nav_category: Optional[str] = Field(None, max_length=100, alias="净值类别")
    asset_market: Optional[str] = Field(None, max_length=100, alias="资产市场")
    currency: Optional[str] = Field(None, max_length=20, alias="币种")


class AssetCodeUpdate(BaseModel):
    """更新资产代码映射请求模型（除代码外所有字段可选）"""
    model_config = {"populate_by_name": True}

    name: Optional[str] = Field(None, min_length=1, max_length=200, alias="名称")
    ts_code: Optional[str] = Field(None, max_length=50, alias="TS代码")
    ts_category: Optional[str] = Field(None, max_length=100, alias="TS类别")
    ak_code: Optional[str] = Field(None, max_length=50, alias="AK代码")
    ak_category: Optional[str] = Field(None, max_length=100, alias="AK类别")
    asset_major: Optional[str] = Field(None, max_length=100, alias="资产大类")
    asset_minor: Optional[str] = Field(None, max_length=100, alias="资产小类")
    asset_detail: Optional[str] = Field(None, max_length=100, alias="资产细分")
    asset_region: Optional[str] = Field(None, max_length=100, alias="资产地区")
    asset_form: Optional[str] = Field(None, max_length=100, alias="资产形态")
    asset_allocation: Optional[str] = Field(None, max_length=100, alias="资产配置")
    nav_category: Optional[str] = Field(None, max_length=100, alias="净值类别")
    asset_market: Optional[str] = Field(None, max_length=100, alias="资产市场")
    currency: Optional[str] = Field(None, max_length=20, alias="币种")


class AssetCodeFilter(BaseModel):
    """资产代码映射筛选模型"""
    keyword: Optional[str] = Field(None, max_length=200)
    asset_major: Optional[str] = Field(None, max_length=100)
    asset_minor: Optional[str] = Field(None, max_length=100)
    nav_category: Optional[str] = Field(None, max_length=100)
    asset_market: Optional[str] = Field(None, max_length=100)
    currency: Optional[str] = Field(None, max_length=20)
    page: int = Field(0, ge=0)
    page_size: int = Field(20, ge=1, le=100)
    sort_field: Optional[str] = Field(None, max_length=50)
    sort_order: Optional[str] = Field(None, pattern=r"^(asc|desc)$")


# ---------------------- 用户账户绑定模型 ----------------------

class UserAccountBindingCreate(BaseModel):
    """新增用户账户绑定请求模型"""
    model_config = {"populate_by_name": True}

    username: str = Field(..., min_length=1, max_length=100, alias="用户")
    account: str = Field(..., min_length=1, max_length=100, alias="账户")
    holder: str = Field(..., min_length=1, max_length=100, alias="持有人")
    ratio: float = Field(..., gt=0, le=1, alias="持有比例", description="持有比例，0-1 之间，如 0.5 表示 50%")
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", alias="生效日期")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="失效日期")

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


class UserAccountBindingUpdate(BaseModel):
    """更新用户账户绑定请求模型"""
    model_config = {"populate_by_name": True}

    ratio: Optional[float] = Field(None, gt=0, le=1, alias="持有比例")
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="生效日期")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="失效日期")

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


class UserAccountBindingFilter(BaseModel):
    """用户账户绑定筛选模型"""
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    username: Optional[str] = Field(None, max_length=100)


# ---------------------- 净值管理模型 ----------------------

class NavRecordCreate(BaseModel):
    """新增净值记录请求模型"""
    code: str = Field(..., min_length=1, max_length=50, description="代码")
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="日期")
    nav_value: float = Field(..., ge=0, description="净值")

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class NavRecordUpdate(BaseModel):
    """更新净值记录请求模型"""
    nav_value: float = Field(..., ge=0, description="净值")


class NavRecordFilter(BaseModel):
    """净值记录筛选模型"""
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    keyword: Optional[str] = Field(None, max_length=200, description="关键词搜索(模糊匹配代码和名称)")
    market: Optional[str] = Field(None, max_length=50)
    date_start: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_end: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    page: int = Field(0, ge=0)
    page_size: int = Field(20, ge=1, le=100)
    sort_field: Optional[str] = Field(None, max_length=50)
    sort_order: Optional[str] = Field(None, pattern=r"^(asc|desc)$")

    @field_validator("date_start", "date_end")
    @classmethod
    def validate_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


# ---------------------- 资金流水模型 ----------------------

class CapitalFlowCreate(BaseModel):
    """新增资金流水请求模型"""
    model_config = {"populate_by_name": True}

    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", alias="日期")
    account: str = Field(..., min_length=1, max_length=100, alias="账户")
    holder: str = Field(..., min_length=1, max_length=100, alias="持有人")
    flow_type: str = Field(..., pattern=r"^(资金转入|资金取出|现金收益|货币兑换)$", alias="类型")
    amount: float = Field(..., ge=0, alias="金额")
    currency: str = Field(default="人民币", max_length=20, alias="币种")
    fee: float = Field(default=0.0, ge=0, alias="手续费")
    exchange_rate: Optional[float] = Field(None, ge=0, alias="汇率")
    source_currency: Optional[str] = Field(None, max_length=20, alias="转出币种")
    target_currency: Optional[str] = Field(None, max_length=20, alias="转入币种")
    source_amount: Optional[float] = Field(None, ge=0, alias="转出金额")
    target_amount: Optional[float] = Field(None, ge=0, alias="转入金额")
    remark: Optional[str] = Field(None, max_length=500, alias="备注")

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("无效的日期格式或日期值")
        return v


class CapitalFlowUpdate(BaseModel):
    """更新资金流水请求模型（所有字段可选）"""
    model_config = {"populate_by_name": True}

    date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$", alias="日期")
    account: Optional[str] = Field(None, min_length=1, max_length=100, alias="账户")
    holder: Optional[str] = Field(None, min_length=1, max_length=100, alias="持有人")
    flow_type: Optional[str] = Field(None, pattern=r"^(资金转入|资金取出|现金收益|货币兑换)$", alias="类型")
    amount: Optional[float] = Field(None, ge=0, alias="金额")
    currency: Optional[str] = Field(None, max_length=20, alias="币种")
    fee: Optional[float] = Field(None, ge=0, alias="手续费")
    exchange_rate: Optional[float] = Field(None, ge=0, alias="汇率")
    source_currency: Optional[str] = Field(None, max_length=20, alias="转出币种")
    target_currency: Optional[str] = Field(None, max_length=20, alias="转入币种")
    source_amount: Optional[float] = Field(None, ge=0, alias="转出金额")
    target_amount: Optional[float] = Field(None, ge=0, alias="转入金额")
    remark: Optional[str] = Field(None, max_length=500, alias="备注")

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


class CapitalFlowFilter(BaseModel):
    """资金流水筛选模型"""
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    flow_type: Optional[str] = Field(None, max_length=50)
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    page: int = Field(0, ge=0)
    page_size: int = Field(20, ge=1, le=100)
    sort_field: Optional[str] = Field(None, max_length=50)
    sort_order: Optional[str] = Field(None, pattern=r"^(asc|desc)$")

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


# ---------------------- 登录日志模型 ----------------------

class AnnualizedReturnParams(BaseModel):
    """年化收益率查询参数模型"""
    start_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    keyword: Optional[str] = Field(None, max_length=200, description="关键词搜索(模糊匹配代码和名称)")
    currency: Optional[str] = Field("人民币", max_length=10, description="币种模式：人民币（默认，统一换算为人民币计算）或本币（按原币种分别计算）")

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


class PeriodReturnsParams(BaseModel):
    """周期收益查询参数模型 — 按年/月/周聚合收益和年化收益率"""
    period: str = Field("year", pattern=r"^(year|month|week)$")
    currency: str = Field("人民币", pattern=r"^(人民币|本币|市场)$")
    year: Optional[int] = Field(None, ge=2000, description="按月/周模式时指定年份")
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)


class TaxStatisticsParams(BaseModel):
    """海外交易年度纳税统计查询参数。"""
    year: int = Field(..., ge=2000, description="纳税年度")
    account: Optional[str] = Field(None, min_length=1, max_length=100)
    holder: Optional[str] = Field(None, min_length=1, max_length=100)

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: int) -> int:
        current_year = datetime.now().year
        if value > current_year:
            raise ValueError("纳税年度不能是未来年份")
        return value


class AssetAccountUpdate(BaseModel):
    """资产账户可维护字段。"""
    overseas: Optional[bool] = Field(None, alias="是否境外")
    is_active: Optional[bool] = None

    model_config = ConfigDict(populate_by_name=True)


class LoginLogFilter(BaseModel):
    """登录日志筛选模型"""
    username: Optional[str] = Field(None, max_length=100)
    page: int = Field(0, ge=0)
    page_size: int = Field(20, ge=1, le=100)
