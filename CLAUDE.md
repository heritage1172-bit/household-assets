## 项目概览

**项目：家庭资产管理 — 多页面优化**

一个用于追踪家庭金融资产的投资/资产管理仪表盘。多页面应用，FastAPI 后端 + 原生 HTML/JS 前端。项目已重构为模块化后端路由和多页面前端，以提升可维护性、性能和基于角色的访问控制。

### 约束条件

- **不迁移框架** — 保持原生 JS/Tailwind，不引入 React/Vue 重写
- **不迁移数据库** — 使用现有 MySQL schema
- **Tailwind 预编译** — 使用 `npm run build:css` 构建静态 CSS（不再使用 CDN 运行时编译），其他 CDN 依赖保持不变（Chart.js, Flatpickr, Font Awesome 等）
- **向后兼容** — 现有 API 端点继续正常工作
- **默认使用中文回复** — 所有对话、解释、建议均使用简体中文输出
- **不主动启动后台服务** — 除非明确要求，否则不启动 Uvicorn 或其他后台服务；代码修改后仅做静态验证（语法检查、导入检查）

## 技术栈

## 语言
- Python 3.x — 后端 API 和数据处理脚本
- HTML5/CSS3/JavaScript (ES6+) — 前端单页应用
- SQL — MySQL 数据库查询（嵌入 Python）

## 运行时
- Python 3.x（通过 Uvicorn 运行 ASGI）
- 虚拟环境：`backend/venv`（Python 3.11）
- 依赖追踪：项目根目录的 `requirements.txt`

## 框架
- FastAPI — REST API 的 ASGI Web 框架（`backend/main.py`）
- Pydantic — 请求/响应数据校验与序列化（`backend/main.py`）
- python-jose — JWT 令牌编码/解码（`backend/main.py`）
- passlib (bcrypt) — 密码哈希与验证（`backend/main.py`）
- Tailwind CSS（预编译）— 实用优先的 CSS 框架，`npm run build:css` 构建到 `frontend/static/css/tailwind.css`
- Chart.js 4.4.8（CDN）— 数据可视化图表（`frontend/index.html`）
- Flatpickr（CDN）— 日期选择器组件（`frontend/index.html`）
- Font Awesome 4.7.0（CDN）— 图标库（`frontend/index.html`）
- Moment.js 2.29.4（CDN）— 日期处理（`frontend/index.html`）
- pandas — 数据处理和 SQL 结果处理（`scripts/update_investment_summary_value - 20260207.py`）
- SQLAlchemy — 数据脚本的 ORM 和数据库引擎（`scripts/update_investment_summary_value - 20260207.py`）
- NumPy — 数值计算（`scripts/update_investment_summary_value - 20260207.py`）
- Uvicorn — FastAPI 的 ASGI 服务器（`backend/main.py`）

## 核心依赖
- `fastapi` — REST API 框架
- `mysql-connector-python` — MySQL 数据库驱动
- `pydantic` — 数据校验
- `python-jose` — JWT 实现
- `passlib[bcrypt]` — 密码哈希
- `uvicorn` — ASGI 服务器
- `pandas` — 脚本中的数据处理
- `sqlalchemy` — 脚本中的数据库 ORM
- `numpy` — 数值计算
- `tailwindcss@^3.4` — CSS 框架（预编译，非 CDN）
- `chart.js@4.4.8` — 图表
- `flatpickr` — 日期选择器
- `moment@2.29.4` — 日期解析/格式化
- `font-awesome@4.7.0` — 图标

## 配置
- `JWT_SECRET_KEY` — JWT 签名密钥（无环境变量时回退到硬编码默认值）
- `Web_DB_HOST` — MySQL 主机（默认：localhost）
- `Web_DB_USER` — MySQL 用户名
- `Web_DB_PASS` — MySQL 密码
- `Web_DB_NAME` — MySQL 数据库名
- `API_HOST` — 服务器绑定地址（默认：0.0.0.0）
- `API_PORT` — 服务器端口（默认：8000）
- `API_RELOAD` — Uvicorn 热重载模式（默认：false）
- `API_WORKERS` — Uvicorn 工作进程数（默认：2）

## 平台要求
- Python 3.x（含 pip）
- MySQL 服务器访问权限
- 现代浏览器
- 支持 ASGI 的服务器（Uvicorn）
- MySQL 数据库（连接信息通过 `Web_DB_HOST` 等环境变量配置）
- FastAPI 提供静态文件服务（前端文件位于 `frontend/` 目录）

## 编码约定

## 命名规范
- Python 后端文件使用 `snake_case.py`：`main.py`
- 数据库脚本包含日期后缀：`update_investment_summary_value - 20260207.py`
- 前端是多页面 HTML 应用，位于 `frontend/` 目录
- 后端（Python）：`snake_case`
- 前端（JavaScript）：`camelCase`
- 全局状态变量在模块作用域声明
- Pydantic 模型使用 `CamelCase`
- SQL 和 pandas DataFrame 使用中文列名

## 代码风格
- 未配置自动格式化工具
- 无 linting 配置文件
- Python 和 JavaScript 均使用 4 空格缩进
- 注释主要使用中文
- 使用重复破折号分隔章节：`# ---------------------- 基础配置 ----------------------`
- JavaScript 中使用 JSDoc 风格的块注释
- 行内注释解释业务逻辑和安全考虑
- `backend/main.py` 和路由模块中大量使用注释，数据库脚本中较少使用

## 导入组织
- 无包结构，Python 文件以脚本或模块方式运行

## 错误处理
- FastAPI `HTTPException` 是主要的错误信号机制
- 状态码使用：`400`（校验）、`401`（认证）、`404`（未找到）、`500`（服务器错误）
- FastAPI 应用注册全局异常处理器（`backend/main.py`）
- 数据库连接使用 `try` / `finally` 块确保关闭
- 响应遵循统一信封格式
- 前端使用 `try` / `catch` 包裹 `async` fetch 操作
- 失败时向前端用户显示通用提示：`alert('数据查询失败，请稍后重试')`
- `fetchWithErrorHandling()` 包装器添加认证头并在非 OK 响应时抛出异常
- `parseResponse()` 安全处理服务器的非 JSON 响应
- 连接测试和批量更新使用 `try` / `except`
- 实现重试逻辑：`max_retries = 3`，间隔 `time.sleep(5)`
- 会话失败时回滚

## 日志
- 使用 Python 内置 `logging` 模块
- 级别为 `DEBUG`，自定义格式
- Logger 命名：`logger = logging.getLogger(__name__)`
- 使用级别：`logger.info()`（成功）、`logger.warning()`（校验/认证失败）、`logger.error()`（异常）、`logger.debug()`（连接关闭）
- 所有日志使用带时间戳的 `print()` 语句
- 使用 `console.error()` 调试失败的请求
- 无结构化日志框架

## 函数设计
- `main.py` 中的函数体量较大（很多超过 100 行）
- 投资数据查询端点（`get_investment_data`）内部包含嵌套辅助函数和大量内联 SQL 生成逻辑
- 前端函数体量适中，通常 10-40 行
- 后端路由处理函数接收 Pydantic 模型作为请求体
- 可选参数使用 `Optional[type] = None` 模式
- 后端端点返回 `Dict[str, Any]`，包含标准化响应信封
- 辅助函数在可行时返回带类型注解的值

## 安全规范
- JWT 令牌存储在前端 `localStorage`
- 每个 API 请求均携带 `Authorization: Bearer <token>` 头
- 通过 `setupAutoLogout()` 定时器处理令牌过期
- `backend/main.py` 和路由模块使用参数化查询（`%s` 占位符）防止 SQL 注入
- **严重例外：** `scripts/update_investment_summary_value - 20260207.py` 使用 f-string 拼接用户数据构造 SQL
- 通过 `passlib.context.CryptContext` 进行 Bcrypt 哈希
- `/api/change-password` 中存在明文密码迁移逻辑

## 模块设计
- 无显式模块导出；Python 文件以脚本或模块方式运行
- FastAPI 应用实例为模块级别：`app = FastAPI(...)`

## 配置
- 后端配置完全由环境变量驱动
- 部分变量提供回退默认值（如 `localhost`、`8000`）
- 缺少必需数据库字段时及早抛出 `ValueError`

## 架构

## 模式概览
- 前端为多页面原生 HTML/JS，CDN 依赖 + 共享 JS 模块
- 后端 API 模块化：`routes/`、`auth/`、`db/`、`middleware/`、`models/` 包
- 无前端框架（React/Vue 等）—— 原生 DOM 操作
- Web 层无构建流水线或打包器
- 批量数据处理脚本独立于 Web 服务器运行
- RBAC 通过 `users` 表的 `角色` 列实现（admin/member）；权限过滤函数目前为空操作

## 分层架构

### 前端层
- 职责：渲染投资仪表盘 UI，处理用户交互，显示图表和表格
- 位置：`frontend/`（holdings.html、admin.html、login.html、analytics.html）
- 内容：多页面 HTML + 共享 CSS/JS 模块 + CDN 库导入
- 依赖：通过 `fetch()` REST 调用 FastAPI 后端
- 调用方：浏览器客户端

### API 层
- 职责：对外暴露认证、投资数据查询、筛选和统计分析的 REST 端点
- 位置：`backend/`（main.py、routes/、auth/、db/、middleware/、models/）
- 内容：FastAPI 应用定义、Pydantic 模型、路由处理函数、JWT 认证、MySQL 查询、权限逻辑
- 依赖：MySQL 数据库（`mysql.connector`），数据库凭证的环境变量
- 调用方：前端页面

### 批处理脚本层
- 职责：回填和计算数据库中的衍生金融字段（净值、收益率、XIRR）
- 位置：`scripts/`
- 内容：Pandas/SQLAlchemy 批量处理、货币转换、累计收益计算、XIRR 求解器
- 依赖：MySQL 数据库（通过 SQLAlchemy，连接串从环境变量获取）
- 调用方：手动运行或通过调度器；可从管理界面触发

### 数据存储层
- 职责：投资记录、每日持仓、净值、交易日和用户访问权限的持久化存储
- 位置：外部 MySQL 服务器
- 内容：`daily_asset_snapshots`、`daily_asset_snapshots_rmb`、`asset_transactions`、`net_value`、`trade_date`、`users` 表
- 调用方：API 层和批处理层

## 核心抽象

### RBAC（基于角色的访问控制）
- 示例：`auth/jwt.py` — `get_user_role_from_db()`、`require_admin()`
- 模式：JWT 令牌识别用户；数据库 `角色` 列映射为 "admin"（完全访问 + 管理）或 "member"（完全数据访问）；`build_permission_where()` 和 `apply_coefficient_to_record()` 目前为空操作

### Pydantic 模型
- 示例：`main.py` 中的 `LoginModel`、`FilterParams`、`DateParam`、`AccountParam`、`DateRangeParam`
- 模式：FastAPI 依赖注入自动校验 JSON 请求体是否符合模型 schema

### 数据库连接工厂
- 示例：`main.py` 中的 `get_db_connection()`
- 模式：从环境变量读取 `Web_DB_HOST`、`Web_DB_USER`、`Web_DB_PASS`、`Web_DB_NAME`；校验必填字段；返回 `mysql.connector.connection.MySQLConnection`

### 统一错误响应
- 示例：`main.py` 中的 `http_exception_handler`、`validation_exception_handler`、`global_exception_handler`
- 模式：FastAPI `@app.exception_handler` 装饰器返回包含 `{success, code, message}` 信封的 `JSONResponse`

## 入口点

### 前端
- 位置：`frontend/`
- 触发方式：由 FastAPI 静态文件服务器或任意静态文件服务器提供服务
- 职责：渲染登录页、仪表盘、管理面板；发起带认证的 fetch 调用至 API

### 后端服务器
- 位置：`backend/main.py`
- 触发方式：`python main.py` 或 `uvicorn main:app`
- 职责：启动 FastAPI/ASGI 服务器，监听可配置的主机/端口/工作进程数

### 批处理脚本
- 位置：`scripts/`
- 触发方式：手动运行或从管理界面触发
- 职责：回填缺失的净值数据，重新计算衍生金融指标，同步外部数据

## 错误处理（架构层）
- FastAPI 全局异常处理器捕获 `HTTPException`、`RequestValidationError` 和未捕获的 `Exception`
- 所有 API 响应使用统一信封：`{"success": bool, "code": int, "message": str, "data": ...}`
- 数据库连接错误将 MySQL 错误码映射为用户友好消息（如 1045 → "数据库认证失败"）
- 批量脚本使用 `try/except` 包裹数据库连接，并通过 stdout 输出带时间戳的错误日志
- 前端捕获 `fetch` 错误并显示在 `#errorState` 或弹窗中