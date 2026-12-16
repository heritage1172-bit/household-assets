"""Tests for script status SSE streams."""

import json
import threading

from routes import scripts


def _decode_sse_event(event):
    assert event.startswith("data: ")
    return json.loads(event.removeprefix("data: ").strip())


def test_sse_stream_pushes_progress_changes_with_same_running_status(monkeypatch):
    statuses = iter([
        {
            "status": "running",
            "current_script": "market",
            "progress": {"current": 0, "total": 4, "current_script": "market"},
        },
        {
            "status": "running",
            "current_script": "nav",
            "progress": {"current": 1, "total": 4, "current_script": "nav"},
        },
        {
            "status": "success",
            "current_script": "",
            "progress": {"current": 4, "total": 4, "current_script": None},
        },
    ])

    monkeypatch.setattr(scripts, "_get_script_status", lambda script_id: next(statuses))
    monkeypatch.setattr(scripts.time, "sleep", lambda seconds: None)

    stream = scripts._sse_stream("sync_all")

    first_event = _decode_sse_event(next(stream))
    second_event = _decode_sse_event(next(stream))

    assert first_event["progress"]["current"] == 0
    assert second_event["status"] == "running"
    assert second_event["current_script"] == "nav"
    assert second_event["progress"]["current"] == 1


def test_sse_stream_sends_heartbeat_when_running_status_is_unchanged(monkeypatch):
    unchanged_running = {
        "status": "running",
        "current_script": "market",
        "progress": {"current": 0, "total": 4, "current_script": "market"},
    }
    statuses = iter([
        unchanged_running,
        unchanged_running,
        {
            "status": "success",
            "current_script": "",
            "progress": {"current": 4, "total": 4, "current_script": None},
        },
    ])
    monotonic_values = iter([0.0, 0.0, 2.0, 2.0])

    monkeypatch.setattr(scripts, "_get_script_status", lambda script_id: next(statuses))
    monkeypatch.setattr(scripts.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(scripts.time, "monotonic", lambda: next(monotonic_values))

    stream = scripts._sse_stream("sync_all", heartbeat_interval_s=1)

    assert next(stream).startswith("data: ")
    assert next(stream) == ": heartbeat\n\n"


def test_sync_all_records_completed_child_event_before_next_script(monkeypatch, tmp_path):
    class ImmediateThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()

    class SuccessfulProcess:
        def __init__(self, *args, **kwargs):
            self.returncode = 0

        def communicate(self):
            return "ok\n", None

    sync_all_updates = []
    original_set_script_status = scripts._set_script_status

    def record_sync_all_updates(script_id, **kwargs):
        if script_id == "sync_all":
            sync_all_updates.append(kwargs.copy())
        original_set_script_status(script_id, **kwargs)

    monkeypatch.setattr(scripts, "STATUS_FILE", tmp_path / "status.json")
    monkeypatch.setattr(scripts, "require_admin", lambda request: "admin")
    monkeypatch.setattr(scripts.threading, "Thread", ImmediateThread)
    monkeypatch.setattr(scripts.subprocess, "Popen", SuccessfulProcess)
    monkeypatch.setattr(scripts, "_set_script_status", record_sync_all_updates)

    result = scripts.sync_all(request=object())

    assert result["success"] is True
    assert any(
        update.get("status") == "running"
        and update.get("completed_script_id") == "market_calendar"
        and update.get("completed_status") == "success"
        and update.get("progress") == {
            "current": 1,
            "total": 4,
            "current_script": "净值同步",
        }
        for update in sync_all_updates
    )


def test_sync_all_keeps_last_completed_child_available_while_next_script_runs(monkeypatch, tmp_path):
    OriginalThread = scripts.threading.Thread
    second_script_started = threading.Event()
    release_second_script = threading.Event()
    process_count = {"value": 0}
    thread_ref = {}

    class ControlledProcess:
        def __init__(self, *args, **kwargs):
            process_count["value"] += 1
            self.index = process_count["value"]
            self.returncode = 0

        def communicate(self):
            if self.index == 2:
                second_script_started.set()
                release_second_script.wait(timeout=10)
            return "ok\n", None

        def poll(self):
            return None

        def terminate(self):
            self.returncode = -15

    class JoinedThread:
        def __init__(self, target, daemon):
            actual = OriginalThread(target=target, daemon=daemon)
            thread_ref["actual"] = actual

        def start(self):
            thread_ref["actual"].start()

    status_file = tmp_path / "status.json"
    monkeypatch.setattr(scripts, "STATUS_FILE", status_file)
    monkeypatch.setattr(scripts, "require_admin", lambda request: "admin")
    monkeypatch.setattr(scripts.threading, "Thread", JoinedThread)
    monkeypatch.setattr(scripts.subprocess, "Popen", ControlledProcess)

    try:
        scripts.sync_all(request=object())
        assert second_script_started.wait(timeout=10)

        status = scripts._load_status()
        assert status["sync_all"]["current_script"] == "净值同步"
        assert status["sync_all"]["progress"] == {
            "current": 1,
            "total": 4,
            "current_script": "净值同步",
        }
        assert status["sync_all"]["completed_script_id"] == "market_calendar"
        assert status["sync_all"]["completed_status"] == "success"
    finally:
        release_second_script.set()
        if "actual" in thread_ref:
            thread_ref["actual"].join(timeout=10)


def test_sync_all_records_real_child_script_duration(monkeypatch, tmp_path):
    class ImmediateThread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()

    current_time = {"value": 100.0}
    durations = iter([7.5, 3.0, 2.0, 1.0])

    class AdvancingProcess:
        def __init__(self, *args, **kwargs):
            self.returncode = 0

        def communicate(self):
            current_time["value"] += next(durations)
            return "ok\n", None

    status_file = tmp_path / "status.json"
    monkeypatch.setattr(scripts, "STATUS_FILE", status_file)
    monkeypatch.setattr(scripts, "require_admin", lambda request: "admin")
    monkeypatch.setattr(scripts.threading, "Thread", ImmediateThread)
    monkeypatch.setattr(scripts.subprocess, "Popen", AdvancingProcess)
    monkeypatch.setattr(scripts.time, "time", lambda: current_time["value"])

    scripts.sync_all(request=object())

    status = scripts._load_status()
    assert status["market_calendar"]["duration_s"] == 7.5
