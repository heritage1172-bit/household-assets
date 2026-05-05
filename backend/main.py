"""FastAPI app factory — slim entry point with middleware and router mounts."""

import logging
from typing import Dict, Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from db.connection import get_db_connection
from routes import auth, investments, admin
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

# 静态文件服务
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")

# CORS 跨域配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://desertspire.chat", "http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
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
app.include_router(investments.router)
app.include_router(admin.router)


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


# ---------------------- 启动入口 ----------------------
if __name__ == "__main__":
    import uvicorn
    import os

    host = os.environ.get("API_HOST", "0.0.0.0")
    port = int(os.environ.get("API_PORT", "8000"))
    reload = os.environ.get("API_RELOAD", "false").lower() == "true"
    workers = int(os.environ.get("API_WORKERS", "2"))

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=reload,
        workers=1 if reload else workers
    )
