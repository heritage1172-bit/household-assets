#!/bin/bash
# ============================================================
# 每日数据更新脚本 — 由 cron 定时触发
# 依次执行：交易日历 → 净值 → 汇率 → 快照计算
# ============================================================
set -euo pipefail

APP_DIR="/www/wwwroot/household-assets"
SCRIPTS_DIR="$APP_DIR/scripts"
LOG_DIR="$APP_DIR/logs"
VENV_PYTHON="$APP_DIR/venv/bin/python"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')

# 创建日志目录
mkdir -p "$LOG_DIR"

# 日志文件（按日期命名）
LOG_FILE="$LOG_DIR/daily_update_$(date '+%Y%m%d').log"

# 加载环境变量
set -a
source "$APP_DIR/.env"
set +a

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

log "=========================================="
log "  每日数据更新开始"
log "=========================================="

run_script() {
    local script="$1"
    local name="$2"

    log ""
    log "--- [$name] 开始 ---"

    cd "$SCRIPTS_DIR"
    if "$VENV_PYTHON" "$script" >> "$LOG_FILE" 2>&1; then
        log "--- [$name] 完成 ✓ ---"
        return 0
    else
        log "--- [$name] 失败 ✗ (退出码: $?) ---"
        return 1
    fi
}

FAILED=0

# 1. 同步交易日历
run_script "sync_market_calendar.py" "同步交易日历" || FAILED=1

# 2. 同步净值
run_script "sync_nav.py" "同步净值" || FAILED=1

# 3. 同步汇率
run_script "sync_exchange_rate.py" "同步汇率" || FAILED=1

# 4. 同步快照（核心：phase1 → phase2本币 → phase2人民币）
run_script "sync_snapshots.py" "同步快照计算" || FAILED=1

log ""
log "=========================================="
if [ "$FAILED" -eq 0 ]; then
    log "  全部完成 ✓"
else
    log "  部分脚本失败，请查看日志 ✗"
fi
log "  日志文件: $LOG_FILE"
log "=========================================="
