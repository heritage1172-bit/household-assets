"""数据库连接模块 — 集中管理 MySQL 连接。"""

import os
import logging
import mysql.connector
from fastapi import HTTPException

# 配置日志（输出到控制台，包含时间和级别）
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)


def get_db_connection() -> mysql.connector.connection.MySQLConnection:
    """从环境变量获取配置，创建并返回数据库连接"""
    try:
        # 从环境变量读取数据库配置（缺失时抛错，避免空值连接）
        db_config = {
            "host": os.environ.get("Web_DB_HOST"),
            "user": os.environ.get("Web_DB_USER"),
            "password": os.environ.get("Web_DB_PASS"),
            "database": os.environ.get("Web_DB_NAME"),
            "charset": "utf8mb4",
            "connect_timeout": 10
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
