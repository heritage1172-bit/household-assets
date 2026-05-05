from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import mysql.connector
from typing import Optional, Dict, Any, List
from fastapi.middleware.cors import CORSMiddleware
import logging
from fastapi.exceptions import RequestValidationError
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
import os
from passlib.handlers.bcrypt import bcrypt

# ---------------------- 基础配置 ----------------------
# 配置日志（输出到控制台，包含时间和级别）
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# 初始化FastAPI应用（ASGI规范，避免WSGI冲突）
app = FastAPI(
    title="投资数据分析API",
    description="提供投资明细查询、收益统计等接口",
    version="1.0.0"
)

# JWT配置（保留原逻辑，确保登录功能正常）
SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 1 #令牌超时时间，用于设置登录用户超时时长

# CORS跨域配置（允许前端域名访问，支持凭证）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://desertspire.chat", "http://localhost:8080"],  # 包含开发和生产域名
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],  # 明确允许的方法，提高安全性
    allow_headers=["Authorization", "Content-Type"],  # 允许前端传递的请求头
)

# ---------------------- 数据库连接（环境变量版） ----------------------
def get_db_connection() -> mysql.connector.connection.MySQLConnection:
    """从环境变量获取配置，创建并返回数据库连接"""
    try:
        # 从环境变量读取数据库配置（缺失时抛错，避免空值连接）
        db_config = {
            "host": os.environ.get("Web_DB_HOST"),
            "user": os.environ.get("Web_DB_USER"),  # 用户名必须从环境变量获取
            "password": os.environ.get("Web_DB_PASS"),  # 密码必须从环境变量获取
            "database": os.environ.get("Web_DB_NAME"),  # 数据库名必须从环境变量获取
            "charset": "utf8mb4",  # 指定字符集，避免中文乱码
            "connect_timeout": 10  # 连接超时时间，避免长期阻塞
        }

        # 验证关键配置是否缺失
        required_fields = ["host", "user", "password", "database"]
        missing_fields = [field for field in required_fields if not db_config[field]]
        if missing_fields:
            error_msg = f"数据库关键配置缺失：{', '.join(missing_fields)}，请检查环境变量"
            logger.error(error_msg)
            raise ValueError(error_msg)

        # 创建数据库连接
        conn = mysql.connector.connect(**db_config)
        if conn.is_connected():
            logger.info(f"数据库连接成功：{db_config['host']}/{db_config['database']}")
            return conn
        else:
            raise ConnectionError("数据库连接已建立，但状态异常")

    except mysql.connector.Error as db_err:
        # 日志记录完整错误（供排查），但返回给前端的信息不暴露数据库名等敏感信息
        logger.error(f"数据库连接错误：{str(db_err)}（错误码：{db_err.errno}）")
        # 根据错误码返回友好提示
        if db_err.errno == 1049:
            user_msg = "数据库服务异常，请联系管理员"
        elif db_err.errno == 1045:
            user_msg = "数据库认证失败，请联系管理员"
        elif db_err.errno == 2003 or db_err.errno == 2005:
            user_msg = "数据库服务器无法连接，请稍后重试"
        else:
            user_msg = "数据库连接失败，请稍后重试"
        raise HTTPException(status_code=500, detail=user_msg)
    except Exception as e:
        logger.error(f"获取数据库连接失败：{str(e)}")
        raise HTTPException(status_code=500, detail="服务器内部错误，请稍后重试")

# ---------------------- 数据模型（Pydantic，确保参数校验正常） ----------------------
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
    date: Optional[str] = None  # 可选日期筛选
    account: Optional[str] = None  # 可选账户筛选
    holder: Optional[str] = None  # 可选持有人筛选
    code: Optional[str] = None  # 可选代码筛选
    name: Optional[str] = None  # 可选名称筛选
    portfolioType: Optional[str] = None  # 可选投资类型筛选（配置/交易）

# 新增账户参数模型（放在这里）
class AccountParam(BaseModel):
    """账户参数模型，用于按账户查询持有人"""
    account: str  # 账户名称（必填）
    portfolioType: Optional[str] = None  # 可选投资类型筛选（配置/交易）

class DateRangeParam(BaseModel):
    """日期范围参数模型，用于日收益统计"""
    start_date: str  # 开始日期：YYYY-MM-DD
    end_date: str    # 结束日期：YYYY-MM-DD
    portfolioType: Optional[str] = None  # 可选投资类型筛选（配置/交易）

class PasswordChangeModel(BaseModel):
    """修改密码请求模型"""
    old_password: str
    new_password: str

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

# ---------------------- 权限辅助函数 ----------------------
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


def get_effective_combinations(username: str, frontend_account: Optional[str] = None,
                                frontend_holder: Optional[str] = None) -> list:
    """获取当前请求下实际有效的组合列表（考虑前端筛选条件叠加）"""
    perms = get_user_permissions(username)
    if perms["type"] == "all":
        return []  # 全部权限不需要组合列表

    if perms["type"] == "restricted":
        effective = []
        for combo in perms["allowed_combinations"]:
            # 叠加前端筛选条件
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
                    # 复制记录，避免修改原始数据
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


def calc_total_income_for_combination(cursor, date: str, account: str, holder: str) -> float:
    """计算单个账户-持有人组合截至指定日期的综合累计收益"""
    # Part 1: 截至日期且币种为人民币的日收益之和
    cursor.execute(
        "SELECT SUM(日收益) AS total_income FROM investment_summary WHERE 日期 <= %s AND 币种 = '人民币' AND 账户 = %s AND 持有人 = %s",
        (date, account, holder)
    )
    part1 = safe_float(cursor.fetchone()["total_income"])

    # Part 2: 截至日期且币种不为人民币的清仓次数大于0的记录的累计收益
    cursor.execute("""
        SELECT SUM(t.累计收益) as total_income
        FROM investment_summary AS t
        INNER JOIN (
            SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
            FROM investment_summary
            WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 > 0 AND 账户 = %s AND 持有人 = %s
            GROUP BY 账户, 持有人, 代码, 清仓次数
        ) AS latest_dates
          ON t.账户 = latest_dates.账户
             AND t.持有人 = latest_dates.持有人
             AND t.代码 = latest_dates.代码
             AND t.清仓次数 = latest_dates.清仓次数
             AND t.日期 = latest_dates.max_date
    """, (date, account, holder))
    part2 = safe_float(cursor.fetchone()["total_income"])

    # Part 3: 截至日期且币种不为人民币的清仓次数为0的记录的累计收益
    cursor.execute("""
        SELECT SUM(t.累计收益) AS total_income
        FROM investment_summary AS t
        INNER JOIN (
            SELECT 账户, 持有人, 代码, MAX(日期) as max_date
            FROM investment_summary
            WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 = 0 AND 账户 = %s AND 持有人 = %s
            GROUP BY 账户, 持有人, 代码
        ) AS latest_dates
          ON t.账户 = latest_dates.账户
             AND t.持有人 = latest_dates.持有人
             AND t.代码 = latest_dates.代码
             AND t.日期 = latest_dates.max_date
    """, (date, account, holder))
    part3 = safe_float(cursor.fetchone()["total_income"])

    return part1 + part2 + part3


# ---------------------- 工具函数 ----------------------
def safe_float(value, default=0.0):
    """安全转换为浮点数"""
    try:
        return float(value or default)
    except (ValueError, TypeError):
        return default


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """生成JWT访问令牌"""
    if not SECRET_KEY:
        raise HTTPException(status_code=500, detail="服务器配置错误：JWT密钥未设置")
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def validate_date_format(date_str: str) -> bool:
    """验证日期格式是否为YYYY-MM-DD"""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False

# ---------------------- 全局异常处理 ----------------------
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """处理HTTP异常（如401未授权、500服务器错误）"""
    logger.warning(f"HTTP异常：{exc.status_code} - {exc.detail}（请求路径：{request.url.path}）")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "code": exc.status_code,
            "message": exc.detail,
            "request_id": str(request.state.request_id) if hasattr(request.state, "request_id") else ""
        }
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """处理请求参数校验异常（如日期格式错误、必填项缺失）"""
    error_details = []
    for err in exc.errors():
        error_details.append({
            "field": err["loc"],
            "message": err["msg"],
            "type": err["type"]
        })
    
    logger.warning(f"参数校验失败：{str(error_details)}（请求路径：{request.url.path}）")
    return JSONResponse(
        status_code=400,
        content={
            "success": False,
            "code": 400,
            "message": "请求参数错误，请检查格式",
            "errors": error_details
        }
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理所有未捕获的异常（兜底）"""
    error_msg = f"服务器内部错误：{str(exc)}"
    logger.error(f"全局异常：{error_msg}（请求路径：{request.url.path}）", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "code": 500,
            "message": "服务器内部错误，请稍后重试",
            "request_id": str(request.state.request_id) if hasattr(request.state, "request_id") else ""
        }
    )

# ---------------------- 基础配置 & 新增密码哈希上下文 ----------------------
# 密码哈希上下文（使用bcrypt算法）
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"  # 自动处理过时的哈希算法
)

#hashed_pwd = pwd_context.hash("password")
#print(hashed_pwd)

# ---------------------- 工具函数 & 新增密码验证函数 ----------------------
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码与哈希密码是否匹配"""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """生成密码的哈希值（用于用户注册时存储）"""
    return pwd_context.hash(password)

@app.post("/api/login", summary="用户登录", description="验证用户名密码，返回JWT令牌")
def login(login_data: LoginModel, request: Request) -> Dict[str, Any]:
    """用户登录接口，验证账号密码后返回访问令牌"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 查询用户（使用参数化查询，防止SQL注入）
        query = "SELECT 账号, 密码 FROM access_users WHERE 账号 = %s LIMIT 1"
        cursor.execute(query, (login_data.username,))
        user = cursor.fetchone()

        # 验证用户是否存在及密码是否正确（使用哈希验证）
        if not user or not pwd_context.verify(login_data.password, user["密码"]):
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        # 生成访问令牌（修复：添加令牌生成代码）
        access_token_expires = timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
        token = create_access_token(  # 新增这行：生成token
            subject=login_data.username,
            expires_delta=access_token_expires
        )

        client_ip = request.client.host if hasattr(request, 'client') else '未知'
        # 获取用户权限信息
        user_perms = get_user_permissions(login_data.username)

        logger.info(f"用户登录成功：{login_data.username}（IP：{client_ip}）")
        return {
            "success": True,
            "code": 200,
            "message": "登录成功",
            "data": {
                "token": token,
                "expires_in": int(access_token_expires.total_seconds()),
                "username": login_data.username,
                "role": user_perms["type"],
                "permissions": user_perms.get("allowed_combinations", [])
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("登录接口数据库连接已关闭")

@app.get("/api/me", summary="获取当前用户信息", description="返回当前登录用户的权限信息")
def get_current_user_info(request: Request) -> Dict[str, Any]:
    """获取当前登录用户信息"""
    username = get_current_username(request)
    perms = get_user_permissions(username)
    return {
        "success": True,
        "code": 200,
        "message": "获取用户信息成功",
        "data": {
            "username": username,
            "role": perms["type"],
            "permissions": perms.get("allowed_combinations", [])
        }
    }


# ---------------------- 新增用户注册接口（用于初始化管理员账号） ----------------------
@app.post("/api/register", summary="用户注册", description="创建新用户（仅管理员可用）")
def register(user_data: LoginModel):
    """注册新用户，将密码加密后存储（实际项目中应添加权限控制）"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 检查用户是否已存在
        cursor.execute("SELECT 账号 FROM access_users WHERE 账号 = %s", (user_data.username,))
        if cursor.fetchone():
            raise HTTPException(status_code=400, detail="用户名已存在")

        # 密码加密后存储
        hashed_password = get_password_hash(user_data.password)
        cursor.execute(
            "INSERT INTO access_users (账号, 密码) VALUES (%s, %s)",
            (user_data.username, hashed_password)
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

# ---------------------- 新增修改密码接口 ----------------------
@app.post("/api/change-password", summary="修改密码", description="验证旧密码后更新为新密码")
async def change_password(password_data: PasswordChangeModel, request: Request) -> Dict[str, Any]:
    """修改密码接口，需要验证旧密码正确性"""
    # 从请求头获取并解析JWT令牌
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=401, detail="未提供认证令牌")

    try:
        # 验证令牌并获取当前用户名
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise HTTPException(status_code=401, detail="令牌解析失败")
    except JWTError:
        raise HTTPException(status_code=401, detail="无效的令牌")

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 查询当前用户信息
        cursor.execute("SELECT 账号, 密码 FROM access_users WHERE 账号 = %s LIMIT 1", (username,))
        user = cursor.fetchone()

        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 验证旧密码（兼容明文密码升级）
        if len(user["密码"]) != 60:  # 判断是否为明文密码
            if user["密码"] != password_data.old_password:
                raise HTTPException(status_code=400, detail="旧密码不正确")
            # 自动升级为加密存储
            hashed_old_password = pwd_context.hash(password_data.old_password)
        else:
            # 已加密存储的密码验证
            if not pwd_context.verify(password_data.old_password, user["密码"]):
                raise HTTPException(status_code=400, detail="旧密码不正确")
            hashed_old_password = user["密码"]

        # 生成新密码的哈希值
        hashed_new_password = pwd_context.hash(password_data.new_password)

        # 更新密码
        cursor.execute(
            "UPDATE access_users SET 密码 = %s WHERE 账号 = %s",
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

@app.get("/api/init", summary="初始化数据", description="获取下拉框初始化数据（账户、持有人及最大日期）")
def get_init_data(request: Request) -> Dict[str, Any]:
    """获取系统初始化数据，包括最大日期用于前端默认值"""
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 构建权限条件
        perm_where, perm_params = build_permission_where(username)

        # 查询distinct数据（减少返回量，提高性能）
        query_map = {
            "accounts": f"SELECT DISTINCT 账户 FROM investment_summary WHERE 账户 IS NOT NULL{perm_where}",
            "holders": f"SELECT DISTINCT 持有人 FROM investment_summary WHERE 持有人 IS NOT NULL{perm_where}",
            "names": f"SELECT DISTINCT 名称 FROM investment_summary WHERE 名称 IS NOT NULL{perm_where}",
            "portfolio_types": f"SELECT DISTINCT 投资类型 FROM investment_summary WHERE 投资类型 IS NOT NULL{perm_where}"
        }

        result = {}
        for key, query in query_map.items():
            cursor.execute(query, perm_params)
            # 提取字段值，转为列表
            result[key] = [row[list(row.keys())[0]] for row in cursor.fetchall()]

        # 新增：查询数据库中的最大日期（叠加权限条件）
        max_date_query = f"SELECT MAX(日期) AS max_date FROM investment_summary WHERE 1=1{perm_where}"
        cursor.execute(max_date_query, perm_params)
        max_date_result = cursor.fetchone()
        result["max_date"] = max_date_result["max_date"] if max_date_result["max_date"] else None

        # 获取用户权限信息返回给前端
        perms = get_user_permissions(username)
        result["user_role"] = perms["type"]
        result["user_permissions"] = perms.get("allowed_combinations", [])

        logger.info(f"初始化数据获取成功：用户{username}，最大日期{result['max_date']}，账户{len(result['accounts'])}个")
        return {
            "success": True,
            "code": 200,
            "message": "初始化数据获取成功",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("初始化接口数据库连接已关闭")


@app.get("/api/available-dates", summary="获取所有可用日期",
         description="返回数据库中存在的所有日期，用于前端日期选择器")
def get_available_dates() -> Dict[str, Any]:
    """获取数据库中所有存在的日期"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 查询所有存在的日期并去重
        query = "SELECT DISTINCT 日期 FROM investment_summary WHERE 日期 IS NOT NULL ORDER BY 日期 DESC"
        cursor.execute(query)

        # 提取日期列表
        dates = [row["日期"] for row in cursor.fetchall()]

        logger.info(f"获取到可用日期 {len(dates)} 个")
        return {
            "success": True,
            "code": 200,
            "message": "可用日期获取成功",
            "data": dates
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("可用日期接口数据库连接已关闭")

@app.post("/api/filters-by-date", summary="按日期获取筛选条件", description="根据指定日期，返回该日期下的可用筛选选项")
def get_filters_by_date(date_param: DateParam, request: Request) -> Dict[str, Any]:
    """根据日期筛选可用的账户、持有人等选项"""
    # 先验证日期格式
    if not validate_date_format(date_param.date):
        raise HTTPException(status_code=400, detail=f"日期格式错误：{date_param.date}，请使用YYYY-MM-DD")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        target_date = date_param.date

        # 构建权限条件
        perm_where, perm_params = build_permission_where(username)

        # 投资类型条件
        type_where = ""
        type_params = []
        if date_param.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [date_param.portfolioType]

        # 按日期查询可用筛选项
        query_map = {
            "accounts": f"SELECT DISTINCT 账户 FROM investment_summary WHERE 日期 = %s AND 账户 IS NOT NULL{type_where}{perm_where}",
            "holders": f"SELECT DISTINCT 持有人 FROM investment_summary WHERE 日期 = %s AND 持有人 IS NOT NULL{type_where}{perm_where}",
            "names": f"SELECT DISTINCT 名称 FROM investment_summary WHERE 日期 = %s AND 名称 IS NOT NULL{type_where}{perm_where}"
        }

        result = {}
        for key, query in query_map.items():
            cursor.execute(query, (target_date,) + tuple(type_params) + tuple(perm_params))
            result[key] = [row[list(row.keys())[0]] for row in cursor.fetchall()]

        logger.info(f"日期{target_date}筛选条件获取成功：用户{username}，投资类型{date_param.portfolioType or '全部'}，账户{len(result['accounts'])}个")
        return {
            "success": True,
            "code": 200,
            "message": f"成功获取{target_date}的筛选条件",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("日期筛选接口数据库连接已关闭")

# 修改holders-by-account接口的参数接收方式
@app.post("/api/holders-by-account", summary="按账户获取持有人",
          description="根据指定账户，返回该账户下的可用持有人选项")
def get_holders_by_account(param: AccountParam, request: Request) -> Dict[str, Any]:  # 使用AccountParam模型接收参数
    """根据账户筛选可用的持有人选项"""
    account = param.account  # 从模型中获取account参数
    if not account:
        raise HTTPException(status_code=400, detail="账户不能为空")

    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 构建权限条件
        perm_where, perm_params = build_permission_where(username)

        # 投资类型条件
        type_where = ""
        type_params = []
        if param.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [param.portfolioType]

        # 按账户查询可用持有人（叠加权限条件和投资类型条件）
        query = f"""
            SELECT DISTINCT 持有人
            FROM investment_summary
            WHERE 账户 = %s AND 持有人 IS NOT NULL{type_where}{perm_where}
        """
        cursor.execute(query, (account,) + tuple(type_params) + tuple(perm_params))
        holders = [row["持有人"] for row in cursor.fetchall()]

        logger.info(f"账户{account}的持有人获取成功：用户{username}，投资类型{param.portfolioType or '全部'}，共{len(holders)}个")
        return {
            "success": True,
            "code": 200,
            "data": {
                "holders": holders
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

@app.post("/api/data", summary="投资明细查询", description="根据指定日期及其他条件筛选投资明细数据，并返回统计信息")
def get_investment_data(params: FilterParams, request: Request) -> Dict[str, Any]:
    """多条件查询投资明细，必须指定日期，支持账户、持有人等附加筛选"""

    # 工具函数：计算列表中指定字段的总和
    def sum_field(data_list, field):
        return sum(safe_float(item.get(field)) for item in data_list)

    conn = None
    try:
        # 日期格式验证
        if params.date and not validate_date_format(params.date):
            raise HTTPException(status_code=400, detail=f"日期格式错误：{params.date}，请使用YYYY-MM-DD")

        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 构建权限条件
        perm_where, perm_params = build_permission_where(username)

        # 构建查询条件
        query = "SELECT * FROM investment_summary WHERE 1=1"
        query_params = []

        # 处理日期条件
        if not params.date:
            # 未传日期返回空数据
            return {
                "success": True,
                "code": 200,
                "message": "请选择查询日期",
                "data": [],
                "statistics": {
                    "total_records": 0,
                    "total_amount": 0,
                    "total_return": 0,
                    "daily_profit_sum": 0,
                    "daily_return_rate": 0.0,
                    "total_income": 0
                }
            }

        # 添加日期条件
        query += " AND 日期 = %s"
        query_params.append(params.date)

        # 其他筛选条件（统一处理非空条件）
        filters = [
            ("account", "账户 = %s"),
            ("holder", "持有人 = %s"),
            ("name", "名称 LIKE %s"),
            ("portfolioType", "投资类型 = %s")
        ]
        for param_name, condition in filters:
            value = getattr(params, param_name)
            if value:
                query += f" AND {condition}"
                query_params.append(f"%{value}%" if param_name == "name" else value)

        # 叠加权限条件
        if perm_where:
            query += perm_where
            query_params.extend(perm_params)

        # 执行查询
        logger.debug(f"投资明细查询SQL：{query}，参数：{query_params}")
        cursor.execute(query, query_params)
        data = cursor.fetchall()

        # 处理年化收益率为空的情况（使用列表推导式简化）
        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

        # 对受限用户应用系数到每条记录
        if perms["type"] == "restricted":
            data = [apply_coefficient_to_record(item, username) for item in data]

        # 计算统计信息（使用工具函数简化）—— 基于系数化后的数据
        total_records = len(data)
        total_amount = sum_field(data, "计算金额")
        total_return = sum_field(data, "累计收益")
        daily_profit_sum = sum_field(data, "日收益")

        # 计算总收益（截止到选定日期的综合累计收益）
        # 对于受限用户，按有效组合分别计算后加权求和
        # 对于全部权限用户，保持原有逻辑
        if perms["type"] == "restricted":
            effective_combos = get_effective_combinations(username, params.account, params.holder)
            total_income = 0.0
            for combo in effective_combos:
                # 如果指定了投资类型，检查该组合的投资类型是否匹配
                if params.portfolioType:
                    cursor.execute(
                        "SELECT DISTINCT 投资类型 FROM investment_summary WHERE 账户 = %s AND 持有人 = %s LIMIT 1",
                        (combo["account"], combo["holder"])
                    )
                    row = cursor.fetchone()
                    if not row or row["投资类型"] != params.portfolioType:
                        continue
                combo_income = calc_total_income_for_combination(
                    cursor, params.date, combo["account"], combo["holder"]
                )
                total_income += combo_income * combo["coefficient"]
        else:
            # 全部权限用户的 total_income 计算逻辑（支持投资类型筛选）
            type_where = ""
            type_params = []
            if params.portfolioType:
                type_where = " AND 投资类型 = %s"
                type_params = [params.portfolioType]

            # 计算第一部分：截至日期且币种为人民币的日收益之和
            base_where_part1 = "WHERE 日期 <= %s AND 币种 = '人民币'"
            if params.account and params.holder:
                total_income_part1_query = f"SELECT SUM(日收益) AS total_income FROM investment_summary {base_where_part1} AND 账户 = %s AND 持有人 = %s{type_where}"
                total_income_part1_params = [params.date, params.account, params.holder] + type_params
            elif params.account:
                total_income_part1_query = f"SELECT SUM(日收益) AS total_income FROM investment_summary {base_where_part1} AND 账户 = %s{type_where}"
                total_income_part1_params = [params.date, params.account] + type_params
            elif params.holder:
                total_income_part1_query = f"SELECT SUM(日收益) AS total_income FROM investment_summary {base_where_part1} AND 持有人 = %s{type_where}"
                total_income_part1_params = [params.date, params.holder] + type_params
            else:
                total_income_part1_query = f"SELECT SUM(日收益) AS total_income FROM investment_summary {base_where_part1}{type_where}"
                total_income_part1_params = [params.date] + type_params
            cursor.execute(total_income_part1_query, total_income_part1_params)
            total_income_part1 = safe_float(cursor.fetchone()["total_income"])

            # 计算第二部分：截至日期且币种不为人民币的清仓次数大于0的记录的累计收益
            base_where_part2 = f"WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 > 0"
            if params.account and params.holder:
                total_income_part2_query = f"""
                    SELECT SUM(t.累计收益) as total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part2} AND 账户 = %s AND 持有人 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码, 清仓次数
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                           AND t.持有人 = latest_dates.持有人
                           AND t.代码 = latest_dates.代码
                           AND t.清仓次数 = latest_dates.清仓次数
                           AND t.日期 = latest_dates.max_date
                """
                total_income_part2_params = [params.date, params.account, params.holder] + type_params
            elif params.account:
                total_income_part2_query = f"""
                    SELECT SUM(t.累计收益) as total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part2} AND 账户 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码, 清仓次数
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                           AND t.持有人 = latest_dates.持有人
                           AND t.代码 = latest_dates.代码
                           AND t.清仓次数 = latest_dates.清仓次数
                           AND t.日期 = latest_dates.max_date
                """
                total_income_part2_params = [params.date, params.account] + type_params
            elif params.holder:
                total_income_part2_query = f"""
                    SELECT SUM(t.累计收益) as total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part2} AND 持有人 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码, 清仓次数
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                           AND t.持有人 = latest_dates.持有人
                           AND t.代码 = latest_dates.代码
                           AND t.清仓次数 = latest_dates.清仓次数
                           AND t.日期 = latest_dates.max_date
                """
                total_income_part2_params = [params.date, params.holder] + type_params
            else:
                total_income_part2_query = f"""
                    SELECT SUM(t.累计收益) as total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part2}{type_where}
                        GROUP BY 账户, 持有人, 代码, 清仓次数
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                           AND t.持有人 = latest_dates.持有人
                           AND t.代码 = latest_dates.代码
                           AND t.清仓次数 = latest_dates.清仓次数
                           AND t.日期 = latest_dates.max_date
                """
                total_income_part2_params = [params.date] + type_params
            cursor.execute(total_income_part2_query, total_income_part2_params)
            total_income_part2 = safe_float(cursor.fetchone()["total_income"])

            # 计算第三部分：截至日期且币种不为人民币的清仓次数为0的记录的累计收益
            base_where_part3 = f"WHERE 日期 <= %s AND 币种 != '人民币' AND 清仓次数 = 0"
            if params.account and params.holder:
                total_income_part3_query = f"""
                    SELECT SUM(t.累计收益) AS total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part3} AND 账户 = %s AND 持有人 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                         AND t.持有人 = latest_dates.持有人
                         AND t.代码 = latest_dates.代码
                         AND t.日期 = latest_dates.max_date
                """
                total_income_part3_params = [params.date, params.account, params.holder] + type_params
            elif params.account:
                total_income_part3_query = f"""
                    SELECT SUM(t.累计收益) AS total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part3} AND 账户 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                         AND t.持有人 = latest_dates.持有人
                         AND t.代码 = latest_dates.代码
                         AND t.日期 = latest_dates.max_date
                """
                total_income_part3_params = [params.date, params.account] + type_params
            elif params.holder:
                total_income_part3_query = f"""
                    SELECT SUM(t.累计收益) AS total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part3} AND 持有人 = %s{type_where}
                        GROUP BY 账户, 持有人, 代码
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                         AND t.持有人 = latest_dates.持有人
                         AND t.代码 = latest_dates.代码
                         AND t.日期 = latest_dates.max_date
                """
                total_income_part3_params = [params.date, params.holder] + type_params
            else:
                total_income_part3_query = f"""
                    SELECT SUM(t.累计收益) AS total_income
                    FROM investment_summary AS t
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, MAX(日期) as max_date
                        FROM investment_summary
                        {base_where_part3}{type_where}
                        GROUP BY 账户, 持有人, 代码
                    ) AS latest_dates
                      ON t.账户 = latest_dates.账户
                         AND t.持有人 = latest_dates.持有人
                         AND t.代码 = latest_dates.代码
                         AND t.日期 = latest_dates.max_date
                """
                total_income_part3_params = [params.date] + type_params
            cursor.execute(total_income_part3_query, total_income_part3_params)
            total_income_part3 = safe_float(cursor.fetchone()["total_income"])

            total_income = total_income_part1 + total_income_part2 + total_income_part3

        # 计算日收益率
        daily_return_rate = 0.0
        if total_amount and (total_amount - daily_profit_sum) != 0:
            daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

        # 格式化返回数据
        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{total_records}条记录",
            "data": data,
            "statistics": {
                "total_records": total_records,
                "total_amount": round(total_amount, 0),
                "total_return": round(total_return, 0),
                "daily_profit_sum": round(daily_profit_sum, 0),
                "daily_return_rate": round(daily_return_rate, 2),
                "total_income": round(total_income, 0)
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("投资明细接口数据库连接已关闭")

@app.post("/api/daily-收益", summary="日收益统计", description="获取符合条件的最近30条交易日的每日收益总和（用于柱状图展示）")
def get_daily_收益(params: DateRangeParam, request: Request) -> Dict[str, Any]:
    """获取最近20个有效交易日（包含A股、港股、美股市场）的每日收益总和"""
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 1. 从trade_date表查询符合条件的日期（包含A股、港股、美股）
        # 先按市场分组统计每个日期包含的市场数量，筛选出包含3个市场的日期
        query_dates = """
            SELECT 日期
            FROM (
                SELECT 日期, COUNT(DISTINCT 市场) AS market_count
                FROM trade_date
                WHERE 市场 IN ('A股', '港股', '美股')
                GROUP BY 日期
                HAVING market_count = 3  # 确保同时包含三个市场
            ) AS valid_dates
            ORDER BY 日期 DESC  # 按日期倒序，取最近的
            LIMIT 20  # 取最近30条
        """
        cursor.execute(query_dates)
        valid_dates = cursor.fetchall()

        if not valid_dates:
            raise HTTPException(status_code=404, detail="未找到符合条件的交易日数据（需同时包含A股、港股、美股）")

        # 提取日期并按正序排列（从早到晚）
        date_list = [item["日期"] for item in valid_dates]
        date_list.sort()  # 正序排列
        start_date = date_list[0]
        end_date = date_list[-1]
        logger.info(f"获取到符合条件的日期范围：{start_date} 至 {end_date}（共{len(date_list)}条）")

        # 处理IN查询的占位符
        placeholders = ", ".join(["%s"] * len(date_list))

        # 投资类型条件
        type_where = ""
        type_params = []
        if params.portfolioType:
            type_where = " AND 投资类型 = %s"
            type_params = [params.portfolioType]

        # 2. 查询这些日期的每日收益总和（根据权限过滤并应用系数）
        if perms["type"] == "restricted":
            # 受限用户：分别查询每个允许的组合，应用系数后合并
            profit_map = {}
            for combo in perms["allowed_combinations"]:
                query_profit = f"""
                    SELECT 日期, SUM(日收益) AS 收益
                    FROM investment_summary
                    WHERE 日期 IN ({placeholders})
                      AND 账户 = %s AND 持有人 = %s{type_where}
                    GROUP BY 日期
                    ORDER BY 日期 ASC
                """
                cursor.execute(query_profit, date_list + [combo["account"], combo["holder"]] + type_params)
                for row in cursor.fetchall():
                    date_val = row["日期"]
                    profit = float(row["收益"]) * combo["coefficient"]
                    profit_map[date_val] = profit_map.get(date_val, 0) + profit
        else:
            # 全部权限用户：支持投资类型筛选
            query_profit = f"""
                SELECT 日期, SUM(日收益) AS 收益
                FROM investment_summary
                WHERE 日期 IN ({placeholders}){type_where}
                GROUP BY 日期
                ORDER BY 日期 ASC
            """
            cursor.execute(query_profit, date_list + type_params)
            db_data = cursor.fetchall()
            profit_map = {
                item["日期"]: float(item["收益"])
                for item in db_data
            }

        # 3. 构建完整结果（确保每个有效日期都有记录，无数据则收益为0）
        result = [
            {
                "date": date,
                "收益": round(profit_map.get(date, 0))  # 无数据时收益为0
            }
            for date in date_list
        ]

        logger.info(f"日收益数据生成成功：用户{username}，共{len(result)}条记录")
        return {
            "success": True,
            "code": 200,
            "message": "日收益数据获取成功",
            "data": result
        }
    
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
            logger.debug("日收益接口数据库连接已关闭")

@app.get("/health", summary="健康检查", description="检查服务是否正常运行及数据库连接状态")
def health_check() -> Dict[str, Any]:
    """服务健康检查接口，用于监控"""
    db_status = "正常"
    try:
        # 测试数据库连接
        conn = get_db_connection()
        conn.close()
    except Exception as e:
        db_status = f"异常：{str(e)[:50]}"  # 截取前50字符，避免返回过长信息
    
    return {
        "success": True,
        "code": 200,
        "message": "服务运行正常",
        "data": {
            "service_status": "running",
            "db_status": db_status,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0.0"
        }
    }

# ---------------------- 启动入口（ASGI规范，避免UVicorn调用错误） ----------------------
if __name__ == "__main__":
    import uvicorn
    # 从环境变量获取启动配置（便于不同环境部署）
    host = os.environ.get("API_HOST", "0.0.0.0")
    port = int(os.environ.get("API_PORT", 8000))
    reload = os.environ.get("API_RELOAD", "false").lower() == "true"  # 开发环境可设为true
    workers = int(os.environ.get("API_WORKERS", 2))  # 生产环境根据CPU核心数调整
    
    logger.info(f"服务启动中：http://{host}:{port}（reload={reload}，workers={workers}）")
    # 启动UVicorn服务器（符合ASGI规范，避免"start_response"参数错误）
    uvicorn.run(
        app="main:app",  # 格式：文件名（不含.py）:FastAPI实例名，若文件名为api.py则改为"api:app"
        host=host,
        port=port,
        reload=reload,
        workers=workers,
        timeout_keep_alive=30  # 长连接超时时间
    )