#!/bin/bash
# ============================================================
# Household Assets — Alibaba Cloud Linux 3 一键部署脚本
# 适配：Alibaba Cloud Linux 3 (OpenAnolis / RHEL 8 兼容)
# 用法：sudo bash deploy.sh
# ============================================================
set -euo pipefail

# ---------------------- 配置变量 ----------------------
APP_DIR="/www/wwwroot/household-assets"
VENV_DIR="$APP_DIR/venv"
SERVICE_NAME="household-assets"
NGINX_USER="nginx"          # Alibaba Cloud Linux 默认 nginx 用户
PYTHON_BIN=""               # 自动检测

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn() { echo -e "${YELLOW}[!]${NC} $*"; }
err()  { echo -e "${RED}[✗]${NC} $*"; exit 1; }

# ---------------------- 权限检查 ----------------------
if [ "$(id -u)" -ne 0 ]; then
    err "请使用 root 权限运行：sudo bash deploy.sh"
fi

echo "=========================================="
echo "  Household Assets 生产环境部署"
echo "  目标系统：Alibaba Cloud Linux 3"
echo "=========================================="
echo ""

# ---------------------- 1. 检测 Python 3.11 ----------------------
log "检测 Python 3.11..."

if command -v python3.11 &>/dev/null; then
    PYTHON_BIN="python3.11"
    log "找到 $(python3.11 --version)"
elif command -v python3 &>/dev/null; then
    PY_VER=$(python3 --version | awk '{print $2}')
    PY_MAJOR=$(echo "$PY_VER" | cut -d. -f1)
    PY_MINOR=$(echo "$PY_VER" | cut -d. -f2)
    if [ "$PY_MAJOR" -ge 3 ] && [ "$PY_MINOR" -ge 9 ]; then
        PYTHON_BIN="python3"
        log "使用系统 Python: $PY_VER"
    else
        warn "系统 Python 版本 $PY_VER 过低，尝试安装 Python 3.11..."
        dnf install -y python3.11 python3.11-pip python3.11-devel || \
            err "无法安装 Python 3.11，请手动安装后重试"
        PYTHON_BIN="python3.11"
        log "已安装 $(python3.11 --version)"
    fi
else
    warn "未找到 Python，开始安装..."
    dnf install -y python3.11 python3.11-pip python3.11-devel || \
        err "无法安装 Python 3.11"
    PYTHON_BIN="python3.11"
    log "已安装 $(python3.11 --version)"
fi

# ---------------------- 2. 检查项目目录 ----------------------
log "检查项目目录..."

if [ ! -d "$APP_DIR" ]; then
    err "项目目录 $APP_DIR 不存在，请先将代码上传到该目录"
fi

if [ ! -f "$APP_DIR/requirements.txt" ]; then
    err "未找到 $APP_DIR/requirements.txt，项目文件不完整"
fi

# ---------------------- 3. 检查 .env 文件 ----------------------
log "检查 .env 配置..."

if [ ! -f "$APP_DIR/.env" ]; then
    if [ -f "$APP_DIR/.env.example" ]; then
        warn ".env 文件不存在，已从 .env.example 复制模板"
        cp "$APP_DIR/.env.example" "$APP_DIR/.env"
        warn "请编辑 $APP_DIR/.env 填入正确的配置后重新运行本脚本"
        exit 0
    else
        err "未找到 .env 或 .env.example 文件"
    fi
fi

# 快速校验必填字段
source "$APP_DIR/.env" 2>/dev/null || true
MISSING=""
[ -z "${JWT_SECRET_KEY:-}" ]  && MISSING="$MISSING JWT_SECRET_KEY"
[ -z "${Web_DB_HOST:-}" ]     && MISSING="$MISSING Web_DB_HOST"
[ -z "${Web_DB_USER:-}" ]     && MISSING="$MISSING Web_DB_USER"
[ -z "${Web_DB_PASS:-}" ]     && MISSING="$MISSING Web_DB_PASS"
[ -z "${Web_DB_NAME:-}" ]     && MISSING="$MISSING Web_DB_NAME"

if [ -n "$MISSING" ]; then
    err ".env 中以下必填项为空：$MISSING"
fi

log ".env 配置检查通过"

# ---------------------- 4. 创建虚拟环境 ----------------------
log "创建 Python 虚拟环境..."

if [ -d "$VENV_DIR" ]; then
    warn "虚拟环境已存在，跳过创建"
else
    $PYTHON_BIN -m venv "$VENV_DIR"
    log "虚拟环境创建完成"
fi

# ---------------------- 5. 安装 Python 依赖 ----------------------
log "安装 Python 依赖..."

"$VENV_DIR/bin/pip" install --upgrade pip -q
"$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"
"$VENV_DIR/bin/pip" install pymysql  # BATCH_DB_URL 需要

log "依赖安装完成"

# ---------------------- 6. 安装/配置 nginx ----------------------
log "检查 nginx..."

if ! command -v nginx &>/dev/null; then
    warn "nginx 未安装，正在安装..."
    dnf install -y nginx
    systemctl enable nginx
    log "nginx 安装完成"
else
    log "nginx 已安装"
fi

# ---------------------- 7. 配置防火墙 ----------------------
log "配置防火墙..."

if command -v firewall-cmd &>/dev/null && systemctl is-active --quiet firewalld 2>/dev/null; then
    for PORT in 80 443; do
        if ! firewall-cmd --list-services | grep -q "http" 2>/dev/null; then
            firewall-cmd --permanent --add-service=http 2>/dev/null && log "已放行 HTTP (80)"
        fi
        if ! firewall-cmd --list-services | grep -q "https" 2>/dev/null; then
            firewall-cmd --permanent --add-service=https 2>/dev/null && log "已放行 HTTPS (443)"
        fi
    done
    firewall-cmd --reload 2>/dev/null
else
    warn "firewalld 未运行，跳过防火墙配置（请自行确保 80/443 端口在安全组中放行）"
    warn "阿里云安全组 → 入方向 → 放行 TCP 80, 443"
fi

# ---------------------- 8. SELinux 处理 ----------------------
log "检查 SELinux..."

if command -v getenforce &>/dev/null && [ "$(getenforce)" != "Disabled" ]; then
    warn "SELinux 处于 $(getenforce) 模式，配置 nginx 反向代理权限..."
    setsebool -P httpd_can_network_connect 1 2>/dev/null && \
        log "已允许 nginx 连接后端 (httpd_can_network_connect=1)" || \
        warn "无法设置 SELinux 布尔值，nginx 可能无法连接后端"
fi

# ---------------------- 9. 设置目录权限 ----------------------
log "设置目录权限..."

# 确保 nginx 用户可以读取项目文件
chown -R root:root "$APP_DIR"
chmod -R 755 "$APP_DIR"
# .env 文件限制读取权限（包含密码）
chmod 600 "$APP_DIR/.env"

# nginx 用户需要对项目目录有执行权限（遍历目录）
# 但对 .env 不需要读权限（FastAPI 以 root 运行时读取）
log "权限设置完成"

# ---------------------- 10. 安装 systemd 服务 ----------------------
log "安装 systemd 服务..."

# 如果项目中已有 service 文件则使用，否则自动生成
SERVICE_SRC="$APP_DIR/deploy/household-assets.service"
SERVICE_DST="/etc/systemd/system/$SERVICE_NAME.service"

if [ -f "$SERVICE_SRC" ]; then
    cp "$SERVICE_SRC" "$SERVICE_DST"
else
    cat > "$SERVICE_DST" << EOF
[Unit]
Description=Household Assets API Service
After=network.target mysql.service mysqld.service mariadb.service
Wants=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR/backend
EnvironmentFile=$APP_DIR/.env
ExecStart=$VENV_DIR/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

# 安全加固
NoNewPrivileges=yes
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
EOF
fi

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
log "systemd 服务已安装"

# ---------------------- 11. 启动服务 ----------------------
log "启动服务..."

systemctl restart "$SERVICE_NAME"
sleep 2

if systemctl is-active --quiet "$SERVICE_NAME"; then
    log "服务启动成功"
else
    warn "服务启动失败，查看日志："
    journalctl -u "$SERVICE_NAME" --no-pager -n 20
    err "请根据以上日志排查问题后重试"
fi

# ---------------------- 12. 验证 ----------------------
log "验证服务..."

HEALTH=$(curl -s http://127.0.0.1:8000/health 2>/dev/null || echo '{"success":false}')
if echo "$HEALTH" | grep -q '"success":true'; then
    log "健康检查通过：$HEALTH"
else
    warn "健康检查失败：$HEALTH"
fi

# ---------------------- 13. 完成提示 ----------------------
echo ""
echo "=========================================="
echo "  部署完成！"
echo "=========================================="
echo ""
echo "  API 健康检查：    http://127.0.0.1:8000/health"
echo "  查看日志：        journalctl -u $SERVICE_NAME -f"
echo "  重启服务：        systemctl restart $SERVICE_NAME"
echo ""
echo "  下一步：修改 nginx（最小改动，不影响其他站点）"
echo ""
echo "  找到 household 域名的 server block，把 location / 中"
echo "  的静态文件配置替换为："
echo ""
echo "    location / {"
echo "        proxy_pass http://127.0.0.1:8000;"
echo "        proxy_set_header Host \$host;"
echo "        proxy_set_header X-Real-IP \$remote_addr;"
echo "        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;"
echo "        proxy_set_header X-Forwarded-Proto \$scheme;"
echo "        proxy_read_timeout 120s;"
echo "    }"
echo ""
echo "  改完后执行：nginx -t && systemctl reload nginx"
echo "  参考：$APP_DIR/deploy/nginx.conf"
echo ""
