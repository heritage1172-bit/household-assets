"""数据库连接模块 — 集中管理 MySQL 连接（支持连接池）。"""

import os
import logging
import threading
import mysql.connector
from mysql.connector.pooling import MySQLConnectionPool
from fastapi import HTTPException

# 配置日志（输出到控制台，包含时间和级别）
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# 连接池实例（模块级单例，首次使用延迟初始化）
_pool: MySQLConnectionPool = None


def _get_db_config() -> dict:
    """从环境变量读取并验证数据库配置"""
    db_config = {
        "host": os.environ.get("Web_DB_HOST"),
        "user": os.environ.get("Web_DB_USER"),
        "password": os.environ.get("Web_DB_PASS"),
        "database": os.environ.get("Web_DB_NAME"),
        "charset": "utf8mb4",
        "connect_timeout": 10,
        "autocommit": False,
    }
    required_fields = ["host", "user", "password", "database"]
    missing_fields = [field for field in required_fields if not db_config[field]]
    if missing_fields:
        error_msg = f"数据库关键配置缺失：{', '.join(missing_fields)}，请检查环境变量"
        logger.error(error_msg)
        raise ValueError(error_msg)
    return db_config


def get_db_connection() -> mysql.connector.connection.MySQLConnection:
    """从连接池获取数据库连接（首次调用初始化连接池，池大小 10）。

    池耗尽时最多等待 10 秒，超时则抛出异常而非无限阻塞。
    """
    global _pool
    try:
        if _pool is None:
            db_config = _get_db_config()
            pool_config = {
                **db_config,
                "pool_name": "household_pool",
                "pool_size": 10,
                "pool_reset_session": True,
            }
            _pool = MySQLConnectionPool(**pool_config)
            logger.info(f"数据库连接池已初始化：{db_config['host']}/{db_config['database']}，池大小 10")

        # 池可能耗尽 → 用超时保护，避免无限阻塞导致服务假死
        conn = [None]
        exc = [None]

        def _get():
            try:
                conn[0] = _pool.get_connection()
            except Exception as e:
                exc[0] = e

        t = threading.Thread(target=_get, daemon=True)
        t.start()
        t.join(timeout=10)

        if t.is_alive():
            logger.error("获取数据库连接超时（10 秒），连接池可能已耗尽")
            raise HTTPException(
                status_code=503,
                detail="数据库连接池繁忙，请稍后重试"
            )

        if exc[0]:
            raise exc[0]

        if conn[0] and conn[0].is_connected():
            return conn[0]
        else:
            if conn[0]:
                try:
                    conn[0].close()
                except Exception:
                    pass
            raise ConnectionError("从连接池获取的连接状态异常")

    except mysql.connector.Error as db_err:
        logger.error(f"数据库连接错误：{str(db_err)}（错误码：{db_err.errno}）")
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
