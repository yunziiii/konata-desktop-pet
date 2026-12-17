#!/usr/bin/env python3
"""Lightweight stdlib-only Antigravity lifecycle hook for Konata Desktop Pet.

Usage (configured in ~/.gemini/config/hooks.json):
    python path/to/agy_hook.py PreInvocation
    python path/to/agy_hook.py PostToolUse
    python path/to/agy_hook.py Stop

Reads Antigravity's camelCase JSON payload from stdin, updates
~/.konata_desktop_pet/agy_sessions.json atomically (never storing prompt or
tool argument contents), and prints `{}` to stdout so Antigravity continues
without interruption.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

SESSION_TTL_SEC = 10 * 60  # Prune stale sessions after 10 min of silence
MAX_SESSIONS = 32
IDLE_READ_SEC = 1.0
MAX_READ_SEC = 4.0
MAX_READ_BYTES = 16 << 20

ANTIGRAVITY_TOOL_GROUPS: dict[str, tuple[str, ...]] = {
    "reading": (
        "read_file",
        "view_file",
        "view_file_outline",
        "view_code_item",
        "view_content_chunk",
        "list_dir",
        "list_directory",
        "find_by_name",
        "find",
        "grep_search",
        "code_search",
        "find_all_references",
        "read_notebook",
        "read_resource",
        "list_resources",
    ),
    "writing": (
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "code_action",
        "file_change",
        "propose_code",
        "edit_notebook",
        "delete_directory",
        "move",
    ),
    "running": (
        "run_command",
        "command_status",
        "send_command_input",
        "read_terminal",
        "shell_exec",
        "execute_notebook",
    ),
    "searching": (
        "search_web",
        "read_url_content",
        "open_browser_url",
        "read_browser_page",
        "browser_subagent",
        "search_marketplace",
    ),
    "drawing": ("generate_image",),
    "delegating": ("invoke_subagent", "send_message", "run_workflow", "swarm"),
    "asking": ("ask_question", "ask_user_question", "request_user_input"),
}

IGNORED_TOOLS = {
    "update_focus",
    "update_steps",
    "task_boundary",
    "notify_user",
    "planner_response",
    "checkpoint",
    "ephemeral_message",
    "system_message",
    "finish",
    "wait",
}


def default_state_file() -> Path:
    custom = os.environ.get("KONATA_PET_AGY_STATE")
    if custom:
        return Path(custom)
    return Path.home() / ".konata_desktop_pet" / "agy_sessions.json"


def classify_tool(tool_name: str, has_error: bool = False) -> str | None:
    """Map an Antigravity tool name to a high-level activity category."""
    if has_error:
        return "oops"
    t = tool_name.strip().lower()
    if not t or t in IGNORED_TOOLS:
        return None
    for activity, names in ANTIGRAVITY_TOOL_GROUPS.items():
        if t in names:
            return activity
    if t.startswith("browser"):
        return "searching"
    if any(k in t for k in ("read", "view", "grep", "list", "find")):
        return "reading"
    if any(k in t for k in ("write", "edit", "replace", "patch", "create")):
        return "writing"
    if any(k in t for k in ("web", "search", "fetch", "url")):
        return "searching"
    if any(k in t for k in ("subagent", "workflow", "delegate", "swarm")):
        return "delegating"
    return "running"


def extract_workspace_name(event: dict[str, Any]) -> str:
    """Extract only the basename of the active workspace (privacy-friendly)."""
    candidates: list[str] = []
    ws_paths = event.get("workspacePaths")
    if isinstance(ws_paths, list) and ws_paths:
        candidates.append(str(ws_paths[0]))
    cwd = event.get("cwd")
    if cwd:
        candidates.append(str(cwd))
    for raw in candidates:
        cleaned = raw.strip().rstrip("/\\")
        if cleaned:
            name = os.path.basename(cleaned)
            if name:
                return name[:40]
    return "Antigravity"


def _read_chunk(fd: int, timeout: float) -> bytes | None:
    """Non-blocking chunk read safe for Windows pipes (PeekNamedPipe)."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        try:
            handle = msvcrt.get_osfhandle(fd)
        except OSError:
            return b""

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        avail = wintypes.DWORD()
        deadline = time.monotonic() + timeout
        while True:
            ok = k32.PeekNamedPipe(
                wintypes.HANDLE(handle),
                None,
                0,
                None,
                ctypes.byref(avail),
                None,
            )
            if not ok:
                if ctypes.get_last_error() == 109:  # ERROR_BROKEN_PIPE
                    return b""
                return os.read(fd, 1 << 16)
            if avail.value:
                return os.read(fd, min(avail.value, 1 << 16))
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.01)

    import select

    ready, _, _ = select.select([fd], [], [], timeout)
    return os.read(fd, 1 << 16) if ready else None


def read_stdin_event() -> dict[str, Any] | None:
    """Read a single JSON object from stdin without hanging on unclosed pipes."""
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        fd = sys.stdin.fileno()
    except (OSError, ValueError):
        return None

    buf = b""
    start = time.monotonic()
    decoder = json.JSONDecoder()
    while len(buf) < MAX_READ_BYTES and time.monotonic() - start < MAX_READ_SEC:
        chunk = _read_chunk(fd, IDLE_READ_SEC)
        if not chunk:
            break
        buf += chunk
        if buf.rstrip()[-1:] != b"}":
            continue
        try:
            parsed, _ = decoder.raw_decode(buf.decode("utf-8").lstrip())
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, UnicodeDecodeError):
            continue

    if not buf:
        return None
    try:
        parsed = json.loads(buf.decode("utf-8", errors="replace"))
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None


def _acquire_lock(lock_file, timeout: float = 0.25) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        try:
            lock_file.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.005)


def _release_lock(lock_file) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file, fcntl.LOCK_UN)
    except OSError:
        pass


def apply_event_to_state(
    book: dict[str, Any],
    event_name: str,
    payload: dict[str, Any],
    *,
    now: float | None = None,
) -> dict[str, Any]:
    """Pure state reducer updating the agy_sessions.json structure."""
    ts = float(now if now is not None else time.time())
    sessions: dict[str, dict[str, Any]] = {}
    raw_sessions = book.get("sessions")
    if isinstance(raw_sessions, dict):
        for sid, rec in raw_sessions.items():
            if not isinstance(rec, dict):
                continue
            updated = float(rec.get("updated_at", 0.0))
            if ts - updated < SESSION_TTL_SEC:
                sessions[str(sid)] = dict(rec)

    conv_id = str(
        payload.get("conversationId")
        or payload.get("sessionId")
        or payload.get("session_id")
        or ""
    ).strip()
    if not conv_id:
        return {
            "version": 1,
            "updated_at": ts,
            "last_event": book.get("last_event"),
            "sessions": sessions,
        }

    workspace = extract_workspace_name(payload)
    model = str(payload.get("modelName") or payload.get("model") or "").strip()[:60]
    call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    tool_name = str(call.get("name") or payload.get("tool_name") or "").strip()
    has_error = bool(payload.get("error"))

    prev = sessions.get(conv_id) or {}
    was_active = bool(prev.get("active", False))
    tool_count = int(prev.get("tool_count", 0))
    started_at = float(prev.get("started_at", ts)) if was_active else ts

    resolved_event = str(payload.get("hookEventName") or event_name or "").strip()
    activity = str(prev.get("activity") or "thinking")
    active = was_active
    termination_reason = ""

    if resolved_event == "SessionStart":
        active = False
        activity = "idle"
        tool_count = 0
        started_at = ts
    elif resolved_event == "PreInvocation":
        inv_num = payload.get("invocationNum")
        if not was_active or inv_num == 0:
            tool_count = 0
            started_at = ts
        active = True
        activity = "thinking"
    elif resolved_event == "PostToolUse":
        mapped = classify_tool(tool_name, has_error=has_error)
        active = True
        if mapped is not None:
            if not has_error:
                tool_count += 1
            activity = mapped
    elif resolved_event == "Stop":
        fully_idle = payload.get("fullyIdle")
        termination_reason = str(payload.get("terminationReason") or "")
        # If Antigravity explicitly indicates background tasks are still running, keep active
        if fully_idle is False:
            active = True
            activity = "running"
        else:
            active = False
            if has_error or termination_reason == "ERROR":
                activity = "error"
            elif termination_reason == "USER_CANCELED":
                activity = "canceled"
            else:
                activity = "done"

    record = {
        "conversation_id": conv_id,
        "workspace": workspace or str(prev.get("workspace") or "Antigravity"),
        "model": model or str(prev.get("model") or ""),
        "active": active,
        "activity": activity,
        "tool": tool_name[:60],
        "tool_count": tool_count,
        "started_at": started_at,
        "updated_at": ts,
        "last_event": resolved_event,
        "error": has_error or termination_reason == "ERROR",
        "termination_reason": termination_reason,
    }
    sessions[conv_id] = record

    # Trim oldest inactive entries if session count grows large
    if len(sessions) > MAX_SESSIONS:
        ordered = sorted(
            sessions.items(),
            key=lambda item: (bool(item[1].get("active")), float(item[1].get("updated_at", 0.0))),
        )
        sessions = dict(ordered[-MAX_SESSIONS:])

    last_event = {
        "conversation_id": conv_id,
        "event": resolved_event,
        "activity": activity,
        "tool": tool_name[:60],
        "workspace": record["workspace"],
        "active": active,
        "error": record["error"],
        "tool_count": tool_count,
        "ts": ts,
    }

    return {
        "version": 1,
        "updated_at": ts,
        "last_event": last_event,
        "sessions": sessions,
    }


def record_event(event_name: str, payload: dict[str, Any], state_path: Path | None = None) -> None:
    """Lock, read, update, and atomically replace agy_sessions.json."""
    target = state_path or default_state_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.parent / ".agy_sessions.lock"

    with open(lock_path, "a+b") as lock_file:
        if not _acquire_lock(lock_file):
            return
        try:
            try:
                existing = json.loads(target.read_text(encoding="utf-8"))
                if not isinstance(existing, dict):
                    existing = {}
            except (OSError, json.JSONDecodeError):
                existing = {}

            updated = apply_event_to_state(existing, event_name, payload)
            tmp = target.parent / f".{target.stem}.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(updated, ensure_ascii=False), encoding="utf-8")
            for attempt in range(8):
                try:
                    tmp.replace(target)
                    break
                except PermissionError:
                    if attempt == 7:
                        raise
                    time.sleep(0.03)
        finally:
            _release_lock(lock_file)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    event_name = args[0] if args else ""
    try:
        payload = read_stdin_event()
        if isinstance(payload, dict):
            record_event(event_name, payload)
    except Exception:
        # Observer hook must never fail or block Antigravity
        pass

    # Antigravity expects valid JSON on stdout for all lifecycle hooks
    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
