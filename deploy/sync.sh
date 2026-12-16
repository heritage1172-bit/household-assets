#!/bin/bash
# ============================================================
# 快速同步脚本 — Mac → 阿里云服务器
# 同步代码后自动重启后端服务
# ============================================================
set -euo pipefail

# 读取本地部署配置（位于仓库外，不进入 Git）
DEPLOY_CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/household-assets/deploy.env"
if [[ -f "$DEPLOY_CONFIG" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$DEPLOY_CONFIG"
    set +a
fi

: "${DEPLOY_SERVER:?请设置 DEPLOY_SERVER（例如 deploy-user@example.com）}"
SERVER="$DEPLOY_SERVER"
REMOTE_DIR="${DEPLOY_REMOTE_DIR:-/www/wwwroot/household-assets}"
SITE_URL="${DEPLOY_SITE_URL:-}"
LOCAL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$LOCAL_DIR/.env"

if [[ ! -f "$ENV_FILE" ]]; then
    echo "错误：未找到本地 .env 文件：$ENV_FILE" >&2
    exit 1
fi
if ! git -C "$LOCAL_DIR" check-ignore -q .env; then
    echo "错误：.env 未被 .gitignore 忽略，拒绝同步" >&2
    exit 1
fi
if git -C "$LOCAL_DIR" ls-files --error-unmatch .env >/dev/null 2>&1; then
    echo "错误：.env 已被 Git 跟踪，拒绝同步" >&2
    exit 1
fi

echo "=========================================="
echo "  Household Assets — 同步到服务器"
echo "=========================================="

# 1. 同步代码
echo ""
echo "[1/4] 同步代码..."

rsync -avz --delete \
    --exclude 'venv/' \
    --exclude 'backend/venv/' \
    --exclude 'node_modules' \
    --exclude '__pycache__' \
    --exclude '.git' \
    --exclude '.env' \
    --exclude '.pytest_cache' \
    --exclude '.claude' \
    --exclude '.superpowers' \
    --exclude '.script_status.json' \
    --exclude 'package-lock.json' \
    --exclude 'tests/' \
    --exclude 'backend/tests/' \
    --exclude 'CLAUDE.md' \
    --exclude 'pytest.ini' \
    --exclude 'start.sh' \
    --exclude 'package.json' \
    --exclude 'tailwind.config.js' \
    --exclude '.env.example' \
    --exclude '.github/' \
    --exclude 'docs/' \
    --exclude 'logs/' \
    --exclude 'generate_pdf.py' \
    "$LOCAL_DIR/" "$SERVER:$REMOTE_DIR/"

# 2. 单独同步 .env，并强制远端权限为 600
echo ""
echo "[2/4] 同步 .env 配置..."

rsync -avz --chmod=F600 "$ENV_FILE" "$SERVER:$REMOTE_DIR/.env"
ssh "$SERVER" "chmod 600 '$REMOTE_DIR/.env'"

# 3. 检查并安装新增的 Python 依赖
echo ""
echo "[3/4] 检查依赖..."

ssh "$SERVER" "cd $REMOTE_DIR && ./venv/bin/pip install -r requirements.txt -q 2>&1 | tail -1"

# 4. 重启服务
echo ""
echo "[4/4] 重启服务..."

ssh "$SERVER" "systemctl restart household-assets && sleep 2 && curl -s http://127.0.0.1:8000/health"

echo ""
echo "=========================================="
echo "  同步完成！"
if [[ -n "$SITE_URL" ]]; then
    echo "  $SITE_URL"
fi
echo "=========================================="
