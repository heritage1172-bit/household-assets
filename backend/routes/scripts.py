"""Script execution endpoints — sync scripts, Excel export, DB backup.

All endpoints in this module require admin privileges.
Scripts are run as subprocesses with status tracking via .script_status.json.
"""

import io
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Generator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from auth.jwt import require_admin
from db.connection import get_db_connection

logger = logging.getLogger(__name__)
router = APIRouter()

# Paths
BASE_DIR = Path(__file__).resolve().parents[2]

SCRIPTS_DIR = BASE_DIR / "scripts"
STATUS_FILE = BASE_DIR / ".script_status.json"
_STATUS_LOCK = threading.RLock()

# Default status template
DEFAULT_STATUS = {
    "status": "idle",
    "last_run": None,
    "duration_s": 0,
    "exit_code": None,
    "output": "",
}


# ---------------------------------------------------------------------------
# Status file helpers
# ---------------------------------------------------------------------------

def _default_script_status() -> dict:
    """Return a fresh copy of the default script status."""
    return dict(DEFAULT_STATUS)


def _load_status() -> dict:
    """Load all script statuses from the JSON status file at project root."""
    with _STATUS_LOCK:
        if STATUS_FILE.exists():
            try:
                return json.loads(STATUS_FILE.read_text("utf-8"))
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("Cannot parse %s (%s); will reset", STATUS_FILE, exc)
        return {}


def _save_status(status: dict) -> None:
    """Atomically write the full status dict to the JSON file."""
    with _STATUS_LOCK:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(status, ensure_ascii=False, indent=2)
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=STATUS_FILE.parent,
            delete=False,
        ) as tmp_file:
            tmp_file.write(payload)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
            tmp_path = Path(tmp_file.name)
        tmp_path.replace(STATUS_FILE)


# On module load, reset any stale "running" statuses left from
# a server restart while scripts were executing.
_reset_count = 0
_stale_statuses = _load_status()
for _sid, _entry in _stale_statuses.items():
    if _entry.get("status") == "running":
        _entry["status"] = "idle"
        _entry["exit_code"] = None
        _reset_count += 1
if _reset_count:
    _save_status(_stale_statuses)
    logger.info("Reset %d stale 'running' script status(es) on startup", _reset_count)


def _get_script_status(script_id: str) -> dict:
    """Return the status dict for *script_id*, or a default if missing."""
    with _STATUS_LOCK:
        status = _load_status()
        return status.get(script_id, _default_script_status())


def _set_script_status(script_id: str, **kwargs) -> None:
    """Merge *kwargs* into the status entry for *script_id* and persist."""
    with _STATUS_LOCK:
        status = _load_status()
        if script_id not in status:
            status[script_id] = _default_script_status()
        status[script_id].update(kwargs)
        _save_status(status)


# ---------------------------------------------------------------------------
# Background script runner
# ---------------------------------------------------------------------------

def _run_script_in_background(
    script_id: str,
    script_name: str,
    script_file: str,
) -> None:
    """Launch *script_file* (under ``SCRIPTS_DIR``) as a daemon subprocess.

    The subprocess inherits the parent environment (which includes
    ``BATCH_DB_URL`` and other vars loaded from ``.env``).  stdout/stderr
    are captured and written into the status file on completion.
    """
    script_path = SCRIPTS_DIR / script_file
    env = os.environ.copy()

    def _run():
        start = time.time()
        _set_script_status(script_id, status="running", output="")

        try:
            proc = subprocess.Popen(
                [sys.executable, str(script_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=env,
                text=True,
            )
            stdout, _ = proc.communicate()
            exit_code = proc.returncode
            duration = time.time() - start

            final_status = "success" if exit_code == 0 else "failed"
            _set_script_status(
                script_id,
                status=final_status,
                last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                duration_s=round(duration, 2),
                exit_code=exit_code,
                output=stdout or "",
            )
            logger.info(
                "Script %s finished: status=%s exit_code=%s duration=%.2fs",
                script_name, final_status, exit_code, duration,
            )

        except FileNotFoundError:
            duration = time.time() - start
            err_msg = f"Script file not found: {script_path}"
            _set_script_status(
                script_id,
                status="failed",
                last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                duration_s=round(duration, 2),
                exit_code=-1,
                output=err_msg,
            )
            logger.error(err_msg)

        except Exception as exc:
            duration = time.time() - start
            _set_script_status(
                script_id,
                status="failed",
                last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                duration_s=round(duration, 2),
                exit_code=-1,
                output=str(exc),
            )
            logger.error("Script %s raised: %s", script_name, exc)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()


# ---------------------------------------------------------------------------
# Sync endpoint helpers
# ---------------------------------------------------------------------------

def _validate_not_running(script_id: str, display_name: str) -> None:
    """Raise 409 if the script identified by *script_id* is already running."""
    status = _get_script_status(script_id)
    if status["status"] == "running":
        raise HTTPException(
            status_code=409,
            detail=f"{display_name}正在运行中",
        )


# ---------------------------------------------------------------------------
# Individual sync endpoints  (POST = launch, GET = status)
# ---------------------------------------------------------------------------

@router.post(
    "/api/admin/market-calendar/sync",
    summary="同步市场日历",
    description="启动市场日历同步脚本（sync_market_calendar.py）",
)
def sync_market_calendar(request: Request) -> Dict[str, Any]:
    """启动市场日历同步"""
    require_admin(request)
    _validate_not_running("market_calendar", "市场日历同步")
    _run_script_in_background("market_calendar", "市场日历同步", "sync_market_calendar.py")
    return {"success": True, "code": 200, "message": "市场日历同步已启动"}


@router.get(
    "/api/admin/market-calendar/sync/status",
    summary="市场日历同步状态",
    description="获取市场日历同步脚本的运行状态",
)
def sync_market_calendar_status() -> Dict[str, Any]:
    """获取市场日历同步状态"""
    status = _get_script_status("market_calendar")
    return {"success": True, "code": 200, "message": "获取状态成功", "data": status}


@router.post(
    "/api/admin/nav/sync",
    summary="同步净值数据",
    description="启动净值同步脚本（sync_nav.py）",
)
def sync_nav(request: Request) -> Dict[str, Any]:
    """启动净值同步"""
    require_admin(request)
    _validate_not_running("nav", "净值同步")
    _run_script_in_background("nav", "净值同步", "sync_nav.py")
    return {"success": True, "code": 200, "message": "净值同步已启动"}


@router.get(
    "/api/admin/nav/sync/status",
    summary="净值同步状态",
    description="获取净值同步脚本的运行状态",
)
def sync_nav_status() -> Dict[str, Any]:
    """获取净值同步状态"""
    status = _get_script_status("nav")
    return {"success": True, "code": 200, "message": "获取状态成功", "data": status}


@router.post(
    "/api/admin/exchange-rate/sync",
    summary="同步汇率数据",
    description="启动汇率同步脚本（sync_exchange_rate.py）",
)
def sync_exchange_rate(request: Request) -> Dict[str, Any]:
    """启动汇率同步"""
    require_admin(request)
    _validate_not_running("exchange_rate", "汇率同步")
    _run_script_in_background("exchange_rate", "汇率同步", "sync_exchange_rate.py")
    return {"success": True, "code": 200, "message": "汇率同步已启动"}


@router.get(
    "/api/admin/exchange-rate/sync/status",
    summary="汇率同步状态",
    description="获取汇率同步脚本的运行状态",
)
def sync_exchange_rate_status() -> Dict[str, Any]:
    """获取汇率同步状态"""
    status = _get_script_status("exchange_rate")
    return {"success": True, "code": 200, "message": "获取状态成功", "data": status}


@router.post(
    "/api/admin/snapshots/sync",
    summary="同步快照数据",
    description="启动快照同步脚本（sync_snapshots.py）",
)
def sync_snapshots(request: Request) -> Dict[str, Any]:
    """启动快照同步"""
    require_admin(request)
    _validate_not_running("snapshots", "快照同步")
    _run_script_in_background("snapshots", "快照同步", "sync_snapshots.py")
    return {"success": True, "code": 200, "message": "快照同步已启动"}


@router.get(
    "/api/admin/snapshots/sync/status",
    summary="快照同步状态",
    description="获取快照同步脚本的运行状态",
)
def sync_snapshots_status() -> Dict[str, Any]:
    """获取快照同步状态"""
    status = _get_script_status("snapshots")
    return {"success": True, "code": 200, "message": "获取状态成功", "data": status}


# ---------------------------------------------------------------------------
# Sync-all cancellation support
# ---------------------------------------------------------------------------

_sync_all_cancel_event: threading.Event | None = None
"""Set when the user requests cancellation of the current sync-all run."""

_sync_all_current_proc: subprocess.Popen | None = None
"""Reference to the currently running subprocess inside sync-all, if any."""

_sync_all_lock = threading.Lock()
"""Protects access to the two globals above."""


def _cancel_sync_all() -> None:
    """Signal the sync-all thread to stop and terminate the current subprocess."""
    global _sync_all_cancel_event, _sync_all_current_proc
    with _sync_all_lock:
        if _sync_all_cancel_event is not None:
            _sync_all_cancel_event.set()
        if _sync_all_current_proc is not None and _sync_all_current_proc.poll() is None:
            _sync_all_current_proc.terminate()


# ---------------------------------------------------------------------------
# Sync-all: run all four scripts sequentially with progress tracking
# ---------------------------------------------------------------------------

@router.post(
    "/api/admin/sync-all",
    summary="同步所有数据",
    description="依次运行市场日历、净值、汇率、快照四个同步脚本",
)
def sync_all(request: Request) -> Dict[str, Any]:
    """启动全量同步（依次运行所有脚本）"""
    require_admin(request)
    _validate_not_running("sync_all", "全量同步")

    # Reset cancellation state
    global _sync_all_cancel_event, _sync_all_current_proc
    with _sync_all_lock:
        _sync_all_cancel_event = threading.Event()
        _sync_all_current_proc = None

    def _run_all():
        global _sync_all_cancel_event, _sync_all_current_proc
        scripts = [
            ("market_calendar", "市场日历同步", "sync_market_calendar.py"),
            ("nav", "净值同步", "sync_nav.py"),
            ("exchange_rate", "汇率同步", "sync_exchange_rate.py"),
            ("snapshots", "快照同步", "sync_snapshots.py"),
        ]
        total = len(scripts)
        start = time.time()

        def _next_script_name(index: int) -> str | None:
            next_index = index + 1
            if next_index >= total:
                return None
            return scripts[next_index][1]

        def _set_sync_all_child_completed(
            index: int,
            script_id: str,
            script_name: str,
            status: str,
            exit_code: int | None,
        ) -> None:
            next_script = _next_script_name(index)
            _set_script_status(
                "sync_all",
                status="running",
                current_script=next_script or "",
                completed_script_id=script_id,
                completed_script_name=script_name,
                completed_status=status,
                completed_exit_code=exit_code,
                updated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                progress={"current": index + 1, "total": total, "current_script": next_script},
            )

        _set_script_status(
            "sync_all",
            status="running",
            progress={"current": 0, "total": total, "current_script": None},
            output="",
        )

        all_output: list[str] = []
        cancelled = False

        for i, (script_id, script_name, script_file) in enumerate(scripts):
            # Check cancellation before starting next script
            with _sync_all_lock:
                if _sync_all_cancel_event is not None and _sync_all_cancel_event.is_set():
                    cancelled = True
                    all_output.append(f"{script_name}已取消（用户终止）")
                    # Mark the pending script as cancelled
                    _set_script_status(script_id, status="cancelled", output="用户终止")
                    break

            _set_script_status(
                "sync_all",
                current_script=script_name,
                updated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                progress={"current": i, "total": total, "current_script": script_name},
            )

            script_path = SCRIPTS_DIR / script_file
            env = os.environ.copy()
            script_start = time.time()
            _set_script_status(script_id, status="running", output="")

            try:
                proc = subprocess.Popen(
                    [sys.executable, str(script_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    env=env,
                    text=True,
                )
                # Store reference so cancel endpoint can terminate it
                with _sync_all_lock:
                    _sync_all_current_proc = proc

                stdout, _ = proc.communicate()
                exit_code = proc.returncode

                # Clear subprocess reference
                with _sync_all_lock:
                    _sync_all_current_proc = None

                # Check if we were cancelled during this script's execution
                with _sync_all_lock:
                    if _sync_all_cancel_event is not None and _sync_all_cancel_event.is_set():
                        cancelled = True
                        # proc.communicate() returned after terminate() — exit_code is -15 or similar
                        _set_script_status(
                            script_id,
                            status="cancelled",
                            last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            duration_s=round(time.time() - script_start, 2),
                            exit_code=exit_code,
                            output=stdout or "",
                        )
                        _set_sync_all_child_completed(
                            i,
                            script_id,
                            script_name,
                            "cancelled",
                            exit_code,
                        )
                        all_output.append(f"{script_name}已取消（exit_code={exit_code}）")
                        break

                final_status = "success" if exit_code == 0 else "failed"
                _set_script_status(
                    script_id,
                    status=final_status,
                    last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    duration_s=round(time.time() - script_start, 2),
                    exit_code=exit_code,
                    output=stdout or "",
                )

                if exit_code == 0:
                    _set_sync_all_child_completed(
                        i,
                        script_id,
                        script_name,
                        "success",
                        exit_code,
                    )
                    all_output.append(f"{script_name}成功")
                else:
                    cancelled = True
                    _set_sync_all_child_completed(
                        i,
                        script_id,
                        script_name,
                        "failed",
                        exit_code,
                    )
                    all_output.append(f"{script_name}失败（exit_code={exit_code}）")
                    break

            except FileNotFoundError:
                with _sync_all_lock:
                    _sync_all_current_proc = None
                cancelled = True
                msg = f"{script_name}失败：脚本文件不存在"
                all_output.append(msg)
                _set_script_status(script_id, status="failed", output=msg)
                break

            except Exception as exc:
                with _sync_all_lock:
                    _sync_all_current_proc = None
                cancelled = True
                msg = f"{script_name}异常：{exc}"
                all_output.append(msg)
                _set_script_status(script_id, status="failed", output=str(exc))
                break

        duration = time.time() - start
        if cancelled:
            final_status = "cancelled"
        else:
            final_status = "success"
        _set_script_status(
            "sync_all",
            status=final_status,
            last_run=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            duration_s=round(duration, 2),
            exit_code=None if cancelled else 0,
            output="\n".join(all_output),
            current_script="",
            progress={"current": total if not cancelled else min(i, total), "total": total, "current_script": None},
        )

        # Clean up global references
        with _sync_all_lock:
            _sync_all_cancel_event = None
            _sync_all_current_proc = None

    thread = threading.Thread(target=_run_all, daemon=True)
    thread.start()

    return {"success": True, "code": 200, "message": "全量同步已启动"}


@router.get(
    "/api/admin/sync-all/status",
    summary="全量同步状态",
    description="获取全量同步的运行状态和进度",
)
def sync_all_status() -> Dict[str, Any]:
    """获取全量同步状态"""
    status = _get_script_status("sync_all")
    return {"success": True, "code": 200, "message": "获取状态成功", "data": status}


# ---------------------------------------------------------------------------
# SSE streaming helpers
# ---------------------------------------------------------------------------


def _sse_stream(script_id: str, heartbeat_interval_s: float = 15):
    """Poll script status every second and yield SSE events on change."""
    last_payload = None
    last_sent_at = time.monotonic()
    while True:
        status = _get_script_status(script_id)
        payload = json.dumps(status, ensure_ascii=False, sort_keys=True)

        if payload != last_payload:
            last_payload = payload
            last_sent_at = time.monotonic()
            yield f"data: {payload}\n\n"
        elif time.monotonic() - last_sent_at >= heartbeat_interval_s:
            last_sent_at = time.monotonic()
            yield ": heartbeat\n\n"

        if status.get("status") in ("success", "failed", "cancelled"):
            break

        time.sleep(1)


def _sse_response(script_id: str):
    """Return a StreamingResponse that streams script status changes via SSE."""
    return StreamingResponse(
        _sse_stream(script_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


# ---------------------------------------------------------------------------
# SSE streaming endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/api/admin/market-calendar/sync/stream",
    summary="市场日历同步状态流",
    description="SSE 实时推送市场日历同步状态变更",
)
def sync_market_calendar_stream():
    """SSE stream for market calendar sync status"""
    return _sse_response("market_calendar")


@router.get(
    "/api/admin/nav/sync/stream",
    summary="净值同步状态流",
    description="SSE 实时推送净值同步状态变更",
)
def sync_nav_stream():
    """SSE stream for nav sync status"""
    return _sse_response("nav")


@router.get(
    "/api/admin/exchange-rate/sync/stream",
    summary="汇率同步状态流",
    description="SSE 实时推送汇率同步状态变更",
)
def sync_exchange_rate_stream():
    """SSE stream for exchange rate sync status"""
    return _sse_response("exchange_rate")


@router.get(
    "/api/admin/snapshots/sync/stream",
    summary="快照同步状态流",
    description="SSE 实时推送快照同步状态变更",
)
def sync_snapshots_stream():
    """SSE stream for snapshots sync status"""
    return _sse_response("snapshots")


@router.get(
    "/api/admin/sync-all/stream",
    summary="全量同步状态流",
    description="SSE 实时推送全量同步状态变更",
)
def sync_all_stream():
    """SSE stream for sync-all status"""
    return _sse_response("sync_all")


@router.post(
    "/api/admin/sync-all/cancel",
    summary="取消全量同步",
    description="请求取消正在运行的全量同步，终止当前脚本",
)
def sync_all_cancel(request: Request) -> Dict[str, Any]:
    """取消正在运行的全量同步"""
    require_admin(request)
    status = _get_script_status("sync_all")
    if status["status"] != "running":
        raise HTTPException(
            status_code=409,
            detail="当前没有正在运行的全量同步",
        )
    _cancel_sync_all()
    return {"success": True, "code": 200, "message": "取消请求已发送"}


# ---------------------------------------------------------------------------
# Excel export
# ---------------------------------------------------------------------------


def _verify_admin(request: Request, token: str = None):
    """验证管理员权限，支持 Authorization header 或 query param token"""
    if token:
        from auth.jwt import SECRET_KEY, ALGORITHM, get_user_role_from_db
        from jose import JWTError, jwt
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            username = payload.get("sub")
            if not username:
                raise HTTPException(status_code=401, detail="令牌解析失败")
            role = get_user_role_from_db(username)
            if role != "admin":
                raise HTTPException(status_code=403, detail="无权访问：需要管理员权限")
            return username
        except JWTError:
            raise HTTPException(status_code=401, detail="无效的令牌")
    else:
        return require_admin(request)

@router.get(
    "/api/admin/export-excel",
    summary="导出 Excel",
    description="导出资产代码表和交易记录为 Excel 文件（.xlsx）",
)
def export_excel(request: Request, token: str = None):
    """导出资产代码表和交易记录为 xlsx 文件。"""
    _verify_admin(request, token)

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 资产代码表
        cursor.execute("SELECT * FROM asset_codes")
        asset_codes = cursor.fetchall()

        # 交易记录
        cursor.execute("SELECT * FROM asset_transactions")
        transactions = cursor.fetchall()

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

    from datetime import date as date_type, datetime as datetime_type
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()

    EXCLUDE_COLS = {"id", "trade_hash"}

    def _write_sheet(ws, sheet_title, rows):
        """写入一个 sheet 并自动格式化日期/时间列"""
        ws.title = sheet_title
        if not rows:
            return
        headers = [k for k in rows[0].keys() if k not in EXCLUDE_COLS]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append([row[k] for k in headers])
        # 对日期/时间类型的单元格应用标准 Excel 格式
        for row_cells in ws.iter_rows(min_row=2, max_row=ws.max_row):
            for cell in row_cells:
                if isinstance(cell.value, date_type):
                    cell.number_format = 'YYYY-MM-DD'
                elif isinstance(cell.value, datetime_type):
                    cell.number_format = 'YYYY-MM-DD HH:MM:SS'

    # Sheet 1: 资产代码表
    _write_sheet(wb.active, "资产代码表", asset_codes)

    # Sheet 2: 交易记录
    _write_sheet(wb.create_sheet("交易记录"), "交易记录", transactions)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    return StreamingResponse(
        buf,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": (
                f"attachment; filename=household-assets_{ts}.xlsx"
            )
        },
    )


# ---------------------------------------------------------------------------
# Database backup (Python-based mysqldump replacement)
# ---------------------------------------------------------------------------

@router.get(
    "/api/admin/backup",
    summary="数据库备份",
    description="导出数据库并返回 SQL 文件",
)
def backup_database(request: Request):
    """通过 MySQL 连接导出数据库为 SQL 文件并流式返回。"""
    require_admin(request)

    def _format_value(val):
        """Convert a Python value to a SQL literal string."""
        if val is None:
            return "NULL"
        if isinstance(val, (int, float)):
            return str(val)
        if isinstance(val, (datetime, date)):
            return "'" + val.strftime("%Y-%m-%d %H:%M:%S") + "'"
        if isinstance(val, bytes):
            return "x'" + val.hex() + "'"
        # escape single quotes, backslashes, and control characters
        s = str(val)
        s = s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
        return "'" + s + "'"

    def _stream_dump() -> Generator[str, None, None]:
        conn = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            # Get database name
            cursor.execute("SELECT DATABASE()")
            db_name = cursor.fetchone()["DATABASE()"]

            # Header
            yield f"-- Household Assets Database Backup\n"
            yield f"-- Host: {os.environ.get('Web_DB_HOST', 'unknown')}\n"
            yield f"-- Database: {db_name}\n"
            yield f"-- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            yield f"CREATE DATABASE IF NOT EXISTS `{db_name}`;\n"
            yield f"USE `{db_name}`;\n\n"

            # Get all tables
            cursor.execute("""
                SELECT TABLE_NAME, TABLE_COMMENT
                  FROM information_schema.TABLES
                 WHERE TABLE_SCHEMA = %s
                   AND TABLE_TYPE = 'BASE TABLE'
                 ORDER BY TABLE_NAME
            """, (db_name,))
            tables = cursor.fetchall()

            for tbl in tables:
                table_name = tbl["TABLE_NAME"]
                comment = tbl["TABLE_COMMENT"]

                yield f"-- ------------------------------------------------------------\n"
                if comment:
                    yield f"-- Table: {table_name} ({comment})\n"
                else:
                    yield f"-- Table: {table_name}\n"
                yield f"-- ------------------------------------------------------------\n\n"

                # DROP and CREATE
                yield f"DROP TABLE IF EXISTS `{table_name}`;\n"
                cursor.execute(f"SHOW CREATE TABLE `{table_name}`")
                row = cursor.fetchone()
                if row:
                    create_sql = row[f"Create Table"]
                    yield create_sql + ";\n\n"

                # Data
                cursor.execute(f"SELECT * FROM `{table_name}`")
                rows = cursor.fetchall()
                if rows:
                    column_names = list(rows[0].keys())
                    cols_formatted = ", ".join(f"`{c}`" for c in column_names)
                    # Batch INSERT statements
                    for row in rows:
                        values = ", ".join(_format_value(row[c]) for c in column_names)
                        yield f"INSERT INTO `{table_name}` ({cols_formatted}) VALUES ({values});\n"
                yield "\n"

            cursor.close()
        except Exception as exc:
            logger.error("backup failed: %s", exc)
            yield f"-- ERROR: {exc}\n"
        finally:
            if conn and conn.is_connected():
                conn.close()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return StreamingResponse(
        _stream_dump(),
        media_type="application/sql",
        headers={
            "Content-Disposition": f"attachment; filename=backup_{timestamp}.sql"
        },
    )
