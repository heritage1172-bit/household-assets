#!/bin/bash
# ============================================================
# 快速同步脚本 — Mac → 阿里云服务器
# 同步代码后自动重启后端服务
# ============================================================
set -euo pipefail

: "${DEPLOY_SERVER:?请设置 DEPLOY_SERVER（例如 deploy-user@example.com）}"
SERVER="$DEPLOY_SERVER"
REMOTE_DIR="${DEPLOY_REMOTE_DIR:-/www/wwwroot/household-assets}"
SITE_URL="${DEPLOY_SITE_URL:-}"
LOCAL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "=========================================="
echo "  Household Assets — 同步到服务器"
echo "=========================================="

# 1. 同步代码
echo ""
echo "[1/3] 同步代码..."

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

# 2. 检查并安装新增的 Python 依赖
echo ""
echo "[2/3] 检查依赖..."

ssh "$SERVER" "cd $REMOTE_DIR && ./venv/bin/pip install -r requirements.txt -q 2>&1 | tail -1"

# 3. 重启服务
echo ""
echo "[3/3] 重启服务..."

ssh "$SERVER" "systemctl restart household-assets && sleep 2 && curl -s http://127.0.0.1:8000/health"

echo ""
echo "=========================================="
echo "  同步完成！"
if [[ -n "$SITE_URL" ]]; then
    echo "  $SITE_URL"
fi
echo "=========================================="
