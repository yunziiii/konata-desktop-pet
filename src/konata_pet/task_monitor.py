"""Background task status monitor: Antigravity hook watcher + tasks.json + localhost HTTP bridge."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .agy_hook import default_state_file
from .agy_integration import AgySnapshot, read_agy_snapshot


def parse_task_payload(raw: dict[str, Any]) -> tuple[int, str] | None:
    """Extract (active_tasks, label) from a JSON payload dict."""
    count_val = raw.get("active_tasks")
    if count_val is None:
        count_val = raw.get("count")
    if count_val is None:
        return None
    try:
        count = max(0, int(count_val))
    except (TypeError, ValueError):
        return None
    label = str(raw.get("label") or "").strip()
    return (count, label)


def create_task_status_bridge(
    tasks_file: Path,
    *,
    agy_state_file: Path | None = None,
    agy_sync_enabled: bool = True,
    http_enabled: bool = True,
    http_port: int = 17823,
    parent=None,
):
    """Create a Qt QObject bridge watching Antigravity sessions, tasks.json, and localhost HTTP."""
    from PySide6.QtCore import QObject, QTimer, Signal

    class TaskStatusBridge(QObject):
        tasks_updated = Signal(int, str)
        agy_snapshot_updated = Signal(object)  # Emits AgySnapshot

        def __init__(self, file_path: Path, agy_path: Path, p=None) -> None:
            super().__init__(p)
            self.tasks_file = file_path
            self.agy_state_file = agy_path
            self.agy_sync_enabled = agy_sync_enabled
            self.active_tasks: int = 0
            self.label: str = ""
            self.latest_agy_snapshot = AgySnapshot()

            self._last_tasks_mtime_ns: int | None = None
            self._last_agy_mtime_ns: int | None = None
            self._last_agy_sig: tuple = ()
            self._server: ThreadingHTTPServer | None = None
            self._thread: threading.Thread | None = None
            self._port: int = http_port
            self._http_enabled: bool = http_enabled

            # Fast 400ms poll for responsive Antigravity progress display + tasks.json
            self._poll_timer = QTimer(self)
            self._poll_timer.setInterval(400)
            self._poll_timer.timeout.connect(self._on_poll)
            self._poll_timer.start()

            if http_enabled:
                self._start_http_server(http_port)

        @property
        def endpoint_url(self) -> str | None:
            if self._server is None:
                return None
            return f"http://127.0.0.1:{self._port}/tasks"

        def sync_state(self, count: int, label: str = "") -> None:
            """Update tracked state when changed from the local UI menu."""
            self.active_tasks = max(0, int(count))
            self.label = label.strip()

        def set_agy_sync_enabled(self, enabled: bool) -> None:
            self.agy_sync_enabled = enabled
            if enabled:
                self._last_agy_mtime_ns = None
                self._poll_agy(force=True)

        def reconfigure(
            self,
            *,
            agy_sync_enabled: bool | None = None,
            http_enabled: bool,
            http_port: int,
        ) -> None:
            if agy_sync_enabled is not None and agy_sync_enabled != self.agy_sync_enabled:
                self.set_agy_sync_enabled(agy_sync_enabled)
            if http_enabled == self._http_enabled and http_port == self._port:
                return
            self.stop_http_server()
            self._http_enabled = http_enabled
            self._port = http_port
            if http_enabled:
                self._start_http_server(http_port)

        def _on_poll(self) -> None:
            self._poll_tasks_file()
            if self.agy_sync_enabled:
                self._poll_agy(force=False)

        def _poll_agy(self, *, force: bool = False) -> None:
            if not self.agy_state_file.is_file():
                if self.latest_agy_snapshot.active_count > 0:
                    self.latest_agy_snapshot = AgySnapshot()
                    self._last_agy_sig = ()
                    self.agy_snapshot_updated.emit(self.latest_agy_snapshot)
                return

            try:
                mtime_ns = self.agy_state_file.stat().st_mtime_ns
            except OSError:
                return

            # Re-read whenever file changed OR while sessions are active (to detect stale timeouts)
            need_read = force or (mtime_ns != self._last_agy_mtime_ns) or (self.latest_agy_snapshot.active_count > 0)
            if not need_read:
                return

            self._last_agy_mtime_ns = mtime_ns
            snapshot = read_agy_snapshot(self.agy_state_file, now=time.time())
            last_ev = snapshot.last_event or {}
            sig = (
                tuple(
                    (s.conversation_id, s.activity, s.tool_count, s.workspace, s.error)
                    for s in snapshot.active_sessions
                ),
                last_ev.get("ts"),
                last_ev.get("event"),
                last_ev.get("activity"),
            )
            if sig != self._last_agy_sig:
                self._last_agy_sig = sig
                self.latest_agy_snapshot = snapshot
                self.agy_snapshot_updated.emit(snapshot)

        def _poll_tasks_file(self) -> None:
            if not self.tasks_file.is_file():
                return
            try:
                stat = self.tasks_file.stat()
                if self._last_tasks_mtime_ns == stat.st_mtime_ns:
                    return
                self._last_tasks_mtime_ns = stat.st_mtime_ns
                raw = json.loads(self.tasks_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return

            parsed = parse_task_payload(raw) if isinstance(raw, dict) else None
            if parsed is None:
                return
            count, label = parsed
            if count != self.active_tasks or label != self.label:
                self.active_tasks = count
                self.label = label
                self.tasks_updated.emit(count, label)

        def _start_http_server(self, port: int) -> None:
            bridge = self

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, format: str, *args) -> None:  # noqa: A002
                    return

                def _send_json(self, code: int, body: dict[str, Any]) -> None:
                    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                def do_GET(self) -> None:  # noqa: N802
                    parsed_url = urlparse(self.path)
                    if parsed_url.path == "/tasks":
                        qs = parse_qs(parsed_url.query)
                        if "count" in qs or "active_tasks" in qs:
                            raw_count = (qs.get("active_tasks") or qs.get("count") or ["0"])[0]
                            raw_label = (qs.get("label") or [""])[0]
                            parsed = parse_task_payload({"active_tasks": raw_count, "label": raw_label})
                            if parsed is None:
                                self._send_json(400, {"error": "invalid active_tasks"})
                                return
                            count, label = parsed
                            bridge.active_tasks = count
                            bridge.label = label
                            bridge.tasks_updated.emit(count, label)
                            self._send_json(200, {"ok": True, "active_tasks": count, "label": label})
                            return
                    if parsed_url.path in ("/", "/status", "/tasks"):
                        snap = bridge.latest_agy_snapshot
                        self._send_json(
                            200,
                            {
                                "active_tasks": bridge.active_tasks,
                                "label": bridge.label,
                                "agy_active_sessions": snap.active_count,
                                "agy_sessions": [
                                    {
                                        "workspace": s.workspace,
                                        "activity": s.activity,
                                        "tool": s.tool,
                                        "tool_count": s.tool_count,
                                    }
                                    for s in snap.active_sessions
                                ],
                            },
                        )
                        return
                    self._send_json(404, {"error": "not found"})

                def do_POST(self) -> None:  # noqa: N802
                    parsed_url = urlparse(self.path)
                    if parsed_url.path != "/tasks":
                        self._send_json(404, {"error": "not found"})
                        return
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        raw_bytes = self.rfile.read(min(length, 16384))
                        payload = json.loads(raw_bytes.decode("utf-8"))
                    except (ValueError, json.JSONDecodeError):
                        self._send_json(400, {"error": "invalid json"})
                        return

                    parsed = parse_task_payload(payload) if isinstance(payload, dict) else None
                    if parsed is None:
                        self._send_json(400, {"error": "missing active_tasks integer"})
                        return
                    count, label = parsed
                    bridge.active_tasks = count
                    bridge.label = label
                    bridge.tasks_updated.emit(count, label)
                    self._send_json(200, {"ok": True, "active_tasks": count, "label": label})

            try:
                server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            except OSError:
                self._server = None
                return

            server.daemon_threads = True
            self._server = server
            self._port = port
            self._thread = threading.Thread(target=server.serve_forever, daemon=True)
            self._thread.start()

        def stop_http_server(self) -> None:
            if self._server is not None:
                try:
                    self._server.shutdown()
                    self._server.server_close()
                except OSError:
                    pass
                self._server = None
                self._thread = None

    return TaskStatusBridge(tasks_file, agy_state_file or default_state_file(), parent)
