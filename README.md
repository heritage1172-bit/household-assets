# 家庭资产管理 — Household Assets

基于 FastAPI 的家庭投资资产管理仪表盘，支持多角色权限控制、实时数据筛选、图表可视化和 AI 智能问答。

## 环境要求

- Python 3.9+
- MySQL 8.0+
- 现代浏览器（Chrome、Firefox、Safari、Edge）
- Node.js（仅修改前端样式时需要，`tailwind.css` 已预编译在仓库中）

## 快速开始

### 1. 克隆项目 & 安装依赖

```bash
git clone <repo-url>
cd household-assets

# 创建虚拟环境（Python 3.11 示例）
python3.11 -m venv backend/venv
source backend/venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入数据库密码等配置
```

必填环境变量：

| 变量 | 必填 | 默认值 | 说明 |
|------|------|--------|------|
| `JWT_SECRET_KEY` | 是 | — | JWT 签名密钥（生成命令：`openssl rand -hex 32`） |
| `Web_DB_HOST` | 是 | localhost | MySQL 数据库地址 |
| `Web_DB_USER` | 是 | — | MySQL 用户名 |
| `Web_DB_PASS` | 是 | — | MySQL 密码 |
| `Web_DB_NAME` | 是 | — | MySQL 数据库名 |
| `API_HOST` | 否 | 0.0.0.0 | 服务器绑定地址 |
| `API_PORT` | 否 | 8000 | 服务器端口 |
| `API_RELOAD` | 否 | false | 热重载（仅开发环境） |
| `API_WORKERS` | 否 | 2 | Uvicorn 工作进程数 |
| `BATCH_DB_URL` | 否 | — | SQLAlchemy 连接串（批量脚本用） |
| `ENVIRONMENT` | 否 | development | 设为 `production` 时启用 HSTS 和脚本 CSP |

### 3. 启动应用

```bash
cd backend
python main.py
# 或
./venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

浏览器访问 `http://localhost:8000`，自动跳转到登录页。

### 4. 运行测试

```bash
pytest -q
```

## 项目结构

```
household-assets/
├── backend/
│   ├── main.py                  # FastAPI 应用入口，中间件、路由挂载
│   ├── auth/
│   │   └── jwt.py               # JWT 认证、权限校验、密码哈希
│   ├── db/
│   │   └── connection.py        # MySQL 数据库连接
│   ├── middleware/
│   │   └── security.py          # 安全头、HTTPS 重定向、API 限流
│   ├── models/
│   │   └── schemas.py           # Pydantic 请求/响应模型
│   ├── routes/
│   │   ├── auth.py              # 登录、注册、修改密码、用户信息
│   │   ├── holdings.py          # 持仓数据查询
│   │   ├── holdings_common.py   # 持仓通用逻辑
│   │   ├── positions.py         # 持仓明细
│   │   ├── trades.py            # 交易记录
│   │   ├── asset_codes.py       # 资产代码管理
│   │   ├── filter_options.py    # 筛选选项
│   │   ├── detail_query.py      # 明细查询
│   │   ├── reports.py           # 收益报表
│   │   ├── capital_flows.py     # 资金流水
│   │   ├── bindings.py          # 账户绑定
│   │   ├── data_check.py        # 数据校验
│   │   ├── ask.py               # AI 智能问答
│   │   ├── scripts.py           # 脚本执行（SSE 进度推送）
│   │   ├── admin.py             # 用户管理
│   │   └── admin_nav.py         # 管理后台导航
│   ├── services/                # 业务服务层
│   ├── utils/
│   │   └── xirr_calculator.py   # XIRR 年化收益率计算
│   └── tests/                   # 路由层单元测试
├── frontend/
│   ├── index.html               # 入口（重定向到登录页）
│   ├── login.html               # 登录页
│   ├── holdings.html            # 持仓仪表盘（首页）
│   ├── positions.html           # 持仓明细
│   ├── transactions.html        # 交易记录
│   ├── analytics.html           # 数据分析
│   ├── admin.html               # 管理后台首页
│   ├── admin-users.html         # 用户管理
│   ├── admin-allocations.html   # 账户分配
│   ├── admin-capital.html       # 资金管理
│   ├── admin-codes.html         # 资产代码管理
│   ├── admin-netvalue.html      # 净值管理
│   ├── admin-trades.html        # 交易管理
│   └── static/
│       ├── css/
│       │   ├── tailwind.css     # Tailwind CSS（预编译）
│       │   ├── tailwind-input.css  # Tailwind 源文件
│       │   ├── shared.css       # 共享样式
│       │   └── font-awesome.min.css
│       └── js/
│           ├── api.js           # API 请求封装
│           ├── auth.js          # 认证工具
│           ├── charts.js        # 图表渲染（Chart.js）
│           ├── tables.js        # 表格渲染
│           ├── filters.js       # 筛选控件
│           ├── dashboard.js     # 仪表盘主逻辑
│           ├── dashboard-*.js   # 仪表盘子模块（AI问答、持仓、排序等）
│           ├── admin.js         # 管理后台主逻辑
│           ├── admin-*.js       # 管理后台子模块
│           └── filter-components.js
├── scripts/                     # 批量数据处理脚本
│   ├── sync_snapshots.py        # 快照同步
│   ├── sync_nav.py              # 净值同步
│   ├── sync_exchange_rate.py    # 汇率同步
│   ├── sync_market_calendar.py  # 交易日历同步
│   ├── snapshot_xirr.py         # XIRR 计算
│   └── ...
├── tests/                       # 集成测试
├── deploy/                      # 生产部署文件
│   ├── deploy.sh                # 一键部署脚本（Alibaba Cloud Linux 3）
│   ├── household-assets.service # systemd 服务配置
│   └── nginx.conf               # nginx 反向代理参考
├── docs/
│   ├── DEPLOYMENT.md            # 部署指南
│   ├── API.md                   # API 文档
│   └── 项目说明文档.md           # 项目说明
├── requirements.txt
├── package.json                 # Tailwind CSS 构建（已预编译，通常不需要）
├── tailwind.config.js
└── .env.example
```

## 前端页面总览

| 页面 | 路径 | 权限 | 说明 |
|------|------|------|------|
| 登录页 | `/login.html` | 公开 | 用户登录 |
| 持仓仪表盘 | `/holdings.html` | 登录用户 | 总览持仓、收益、图表、AI 问答 |
| 持仓明细 | `/positions.html` | 登录用户 | 单只持仓详细数据 |
| 交易记录 | `/transactions.html` | 登录用户 | 交易流水查询 |
| 数据分析 | `/analytics.html` | 登录用户 | 收益分析与报表 |
| 管理后台 | `/admin.html` | 管理员 | 后台管理入口 |
| 用户管理 | `/admin-users.html` | 管理员 | 用户的增删改查 |
| 账户分配 | `/admin-allocations.html` | 管理员 | 账户持有分配 |
| 资金管理 | `/admin-capital.html` | 管理员 | 资金流水管理 |
| 资产代码 | `/admin-codes.html` | 管理员 | 资产代码维护 |
| 净值管理 | `/admin-netvalue.html` | 管理员 | 净值数据维护 |
| 交易管理 | `/admin-trades.html` | 管理员 | 交易记录管理 |

## API 接口概览

完整 API 文档启动后访问 `/docs`（Swagger UI 自动生成）。

### 认证类
| 端点 | 方法 | 权限 | 说明 |
|------|------|------|------|
| `/api/login` | POST | 公开 | 用户登录，返回 JWT |
| `/api/me` | GET | 登录 | 获取当前用户信息 |
| `/api/register` | POST | 管理员 | 注册新用户 |
| `/api/change-password` | POST | 登录 | 修改密码 |

### 业务类
| 端点 | 方法 | 权限 | 说明 |
|------|------|------|------|
| `/api/holdings` | POST | 登录 | 持仓数据汇总 |
| `/api/positions` | POST | 登录 | 持仓明细查询 |
| `/api/transactions` | POST | 登录 | 交易记录查询 |
| `/api/detail-query` | POST | 登录 | 多维度明细查询 |
| `/api/filter-options` | GET | 登录 | 获取筛选选项 |
| `/api/reports/*` | POST | 登录 | 收益报表 |
| `/api/capital-flows` | POST | 登录 | 资金流水 |
| `/api/bindings` | GET/POST | 登录 | 账户绑定关系 |
| `/api/ask` | POST | 登录 | AI 智能问答 |

### 管理类
| 端点 | 方法 | 权限 | 说明 |
|------|------|------|------|
| `/api/admin/users` | CRUD | 管理员 | 用户管理 |
| `/api/admin/codes` | CRUD | 管理员 | 资产代码管理 |
| `/api/admin/trades` | CRUD | 管理员 | 交易管理 |
| `/api/admin/net-value` | POST | 管理员 | 净值录入 |
| `/api/admin/capital` | POST | 管理员 | 资金流水管理 |
| `/api/admin/data-check` | POST | 管理员 | 数据校验 |
| `/api/scripts/execute` | POST | 管理员 | 执行批量脚本（SSE） |

### 系统类
| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查（含数据库连接状态） |
| `/admin-nav` | GET | 管理后台导航菜单 |

## 技术栈

**后端**
- FastAPI — ASGI Web 框架
- Pydantic — 数据校验与序列化
- Uvicorn — ASGI 服务器
- MySQL Connector — 数据库驱动
- python-jose — JWT 令牌
- passlib (bcrypt) — 密码哈希
- slowapi — API 限流
- pyxirr — XIRR 年化收益率计算
- Anthropic SDK — AI 智能问答
- pandas / NumPy — 批量数据处理

**前端**
- 原生 JavaScript（无框架）
- Tailwind CSS 3.4（预编译）
- Chart.js 4.4 — 图表可视化
- Flatpickr — 日期选择器
- Moment.js — 日期处理
- Font Awesome 4.7 — 图标

## 生产部署

项目已内置完整的生产部署套件，请参考：

- **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** — 详细部署指南（systemd + nginx + SSL）
- **[deploy/deploy.sh](deploy/deploy.sh)** — Alibaba Cloud Linux 3 一键部署脚本
- **[deploy/nginx.conf](deploy/nginx.conf)** — nginx 反向代理配置参考

部署架构：

```
用户浏览器 → HTTPS (nginx) → 127.0.0.1:8000 (Uvicorn/FastAPI)
                                  ├── 前端静态文件 (frontend/)
                                  └── API 接口 (/api/*)
```

## 安全特性

- JWT 令牌认证，支持自动过期登出
- 基于角色的访问控制（管理员 / 普通成员）
- Bcrypt 密码哈希
- SQL 参数化查询防注入
- 生产环境自动 HTTPS 重定向 + HSTS
- Content-Security-Policy 安全头
- API 限流保护（登录与修改密码接口）

## License

本项目采用 [MIT License](LICENSE) 开源。
