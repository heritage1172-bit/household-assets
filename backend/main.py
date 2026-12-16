"""FastAPI app factory — slim entry point with middleware and router mounts."""

import logging
import os
from typing import Dict, Any


# 计算项目根目录（backend/main.py → 项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")


def _load_dotenv():
    """自动加载项目根目录的 .env 文件（开发环境便利）。"""
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                # 仅当环境变量尚未设置时才填充，允许外部覆盖
                if key and key not in os.environ:
                    os.environ[key] = value


# 模块导入前加载 .env，确保 JWT 密钥等配置就绪
_load_dotenv()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from db.connection import get_db_connection
from routes import auth, holdings, admin, trades, scripts, bindings, ask, admin_nav, data_check, capital_flows, admin_accounts, filter_options, detail_query, asset_codes, reports, tax_reports
from middleware.security import (
    SecurityHeadersMiddleware,
    HTTPSRedirectMiddleware,
    limiter,
    _rate_limit_exceeded_handler,
    RateLimitExceeded,
)


# ---------------------- 日志配置 ----------------------
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)


# ---------------------- 应用工厂 ----------------------
app = FastAPI(
    title="投资数据分析API",
    description="提供投资明细查询、收益统计等接口",
    version="1.0.0"
)

# CORS 跨域配置（开发环境放宽限制，允许局域网访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# 安全中间件（CORS 之后，路由之前）
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(HTTPSRedirectMiddleware)

# 根路径重定向到登录页
@app.get("/", include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/login.html")

# 注册路由
app.include_router(auth.router)
app.include_router(holdings.router)
app.include_router(admin.router)
app.include_router(trades.router)
app.include_router(asset_codes.router)
app.include_router(filter_options.router)
app.include_router(detail_query.router)
app.include_router(scripts.router)
app.include_router(bindings.router)
app.include_router(ask.router)
app.include_router(admin_nav.router)
app.include_router(data_check.router)
app.include_router(capital_flows.router)
app.include_router(admin_accounts.router)
app.include_router(reports.router)
app.include_router(tax_reports.router)


# ---------------------- 异常处理 ----------------------
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    logger.warning(f"HTTP异常：{exc.status_code} - {exc.detail}（路径：{request.url.path}）")
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "code": exc.status_code, "message": exc.detail}
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    logger.warning(f"参数校验失败：{errors}（路径：{request.url.path}）")
    error_msg = "；".join([f"{err['loc'][-1]}：{err['msg']}" for err in errors])
    return JSONResponse(
        status_code=400,
        content={"success": False, "code": 400, "message": f"请求参数错误：{error_msg}"}
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"未捕获异常：{str(exc)}（路径：{request.url.path}）", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"success": False, "code": 500, "message": "服务器内部错误，请稍后重试"}
    )


# 注册限流器状态与异常处理器
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ---------------------- 健康检查 ----------------------
@app.get("/health", summary="健康检查", description="检查服务是否正常运行及数据库连接状态")
def health_check() -> Dict[str, Any]:
    """服务健康检查接口，用于监控"""
    db_status = "正常"
    try:
        conn = get_db_connection()
        conn.close()
    except Exception as e:
        db_status = f"异常：{str(e)[:50]}"

    return {
        "success": True,
        "code": 200,
        "message": "服务运行正常",
        "data": {
            "status": "healthy",
            "database": db_status,
            "version": "1.0.0"
        }
    }


# 自定义 StaticFiles：对 HTML 文件禁用缓存，避免浏览器 304 响应
# 导致内联脚本不被重新执行，页面无法正常渲染
class NoCacheStaticFiles(StaticFiles):
    async def __call__(self, scope, receive, send):
        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))
                path = scope.get("path", "")
                if path.endswith(".html") or path == "/" or path.endswith("/"):
                    headers[b"cache-control"] = b"no-cache, no-store, must-revalidate"
                elif path.endswith(".js") or path.endswith(".css"):
                    # 静态资源允许浏览器缓存 5 分钟，避免更新后浏览器加载旧版本
                    headers[b"cache-control"] = b"public, max-age=300"
                message["headers"] = list(headers.items())
            await send(message)

        await super().__call__(scope, receive, send_wrapper)


# 静态文件服务（使用绝对路径，确保无论从哪个目录启动都能找到）
# 注意：必须放在所有 API 路由之后，否则 mount("/") 会覆盖 API 路由
app.mount("/static", NoCacheStaticFiles(directory=os.path.join(FRONTEND_DIR, "static")), name="static")
app.mount("/", NoCacheStaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


# ---------------------- 启动入口 ----------------------
if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("API_HOST", "0.0.0.0")
    port = int(os.environ.get("API_PORT", "8000"))
    reload = os.environ.get("API_RELOAD", "false").lower() == "true"
    workers = int(os.environ.get("API_WORKERS", "2"))

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=reload,
        workers=workers
    )
