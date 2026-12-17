"""Antigravity hooks.json installer and live session snapshot parser."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .agy_hook import SESSION_TTL_SEC, default_state_file

HOOK_KEY = "konata-pet"

ACTIVITY_LABELS: dict[str, str] = {
    "thinking": "思考规划中",
    "reading": "阅读代码中",
    "writing": "编写修改代码",
    "running": "执行命令中",
    "searching": "检索网页中",
    "drawing": "生成图像中",
    "delegating": "调度子代理",
    "asking": "等待你的回复",
    "oops": "工具报错啦",
    "done": "已完成",
    "error": "执行出错",
    "canceled": "已取消",
    "idle": "空闲",
}


def default_agy_hooks_path() -> Path:
    """Return Antigravity's global hooks.json path (~/.gemini/config/hooks.json)."""
    return Path.home() / ".gemini" / "config" / "hooks.json"


def agy_hook_script_path() -> Path:
    """Return absolute path to the bundled agy_hook.py script."""
    return Path(__file__).resolve().parent / "agy_hook.py"


def build_hook_entry(
    python_exe: str | None = None,
    script_path: Path | None = None,
) -> dict[str, Any]:
    """Build the `konata-pet` block for Antigravity's hooks.json."""
    py = str(Path(python_exe or sys.executable).resolve()).replace("\\", "/")
    script = str((script_path or agy_hook_script_path()).resolve()).replace("\\", "/")

    def _cmd(event_name: str) -> str:
        # Quote paths if they contain spaces or non-ASCII paths safely
        py_part = f'"{py}"' if " " in py else py
        sc_part = f'"{script}"' if " " in script else script
        return f"{py_part} {sc_part} {event_name}"

    return {
        "PreInvocation": [
            {
                "type": "command",
                "command": _cmd("PreInvocation"),
                "timeout": 5,
            }
        ],
        "PostToolUse": [
            {
                "matcher": "*",
                "hooks": [
                    {
                        "type": "command",
                        "command": _cmd("PostToolUse"),
                        "timeout": 5,
                    }
                ],
            }
        ],
        "Stop": [
            {
                "type": "command",
                "command": _cmd("Stop"),
                "timeout": 5,
            }
        ],
    }


def is_agy_hook_installed(hooks_path: Path | None = None) -> bool:
    """Return True if the konata-pet block exists and is enabled in hooks.json."""
    target = hooks_path or default_agy_hooks_path()
    if not target.is_file():
        return False
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return False
    block = data.get(HOOK_KEY) if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return False
    return block.get("enabled", True) is not False


def install_agy_hook(
    hooks_path: Path | None = None,
    *,
    python_exe: str | None = None,
    script_path: Path | None = None,
) -> tuple[Path, Path | None]:
    """Safely merge `konata-pet` into hooks.json without touching existing hooks (e.g. crosspet).

    Returns (hooks_path, backup_path_or_none).
    """
    target = hooks_path or default_agy_hooks_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    existing: dict[str, Any] = {}
    backup_path: Path | None = None
    if target.is_file():
        raw_text = target.read_text(encoding="utf-8-sig")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup_path = target.with_name(f"{target.name}.bak-konata-pet-{stamp}")
        backup_path.write_text(raw_text, encoding="utf-8")
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict):
                existing = parsed
        except json.JSONDecodeError as exc:
            raise ValueError(f"Cannot parse existing {target}: {exc}") from exc

    existing[HOOK_KEY] = build_hook_entry(python_exe=python_exe, script_path=script_path)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return (target, backup_path)


def uninstall_agy_hook(hooks_path: Path | None = None) -> bool:
    """Remove only the `konata-pet` key from hooks.json, preserving all other hooks."""
    target = hooks_path or default_agy_hooks_path()
    if not target.is_file():
        return False
    try:
        data = json.loads(target.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict) or HOOK_KEY not in data:
        return False

    del data[HOOK_KEY]
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    return True


@dataclass(frozen=True)
class AgySessionInfo:
    """Snapshot of a single Antigravity conversation tracked by hooks."""

    conversation_id: str
    workspace: str
    activity: str
    tool: str
    tool_count: int
    active: bool
    started_at: float
    updated_at: float
    error: bool = False
    termination_reason: str = ""

    @property
    def activity_label(self) -> str:
        return ACTIVITY_LABELS.get(self.activity, self.activity or "处理中")

    def elapsed_text(self, now: float | None = None) -> str:
        cur = now if now is not None else time.time()
        secs = max(0, int(cur - self.started_at))
        mins, rem = divmod(secs, 60)
        return f"{mins:02d}:{rem:02d}"


@dataclass(frozen=True)
class AgySnapshot:
    """Aggregated view of all live Antigravity sessions."""

    active_sessions: tuple[AgySessionInfo, ...] = field(default_factory=tuple)
    last_event: dict[str, Any] | None = None
    updated_at: float = 0.0

    @property
    def active_count(self) -> int:
        return len(self.active_sessions)

    def summary_hud_text(self, now: float | None = None) -> str:
        """Compact one-line progress label for the floating Task HUD pill."""
        count = self.active_count
        if count == 0:
            return ""
        lead = self.active_sessions[0]
        step_note = f" · {lead.tool_count}步" if lead.tool_count > 0 else ""
        if count == 1:
            return f"⚡ AGY · {lead.workspace} · {lead.activity_label}{step_note}"
        return f"⚡ AGY ×{count} · {lead.workspace} 等 · {lead.activity_label}"

    def tooltip_lines(self, now: float | None = None) -> list[str]:
        """Detailed multi-line summary for tray tooltip or menu."""
        if not self.active_sessions:
            return []
        lines = [f"⚡ Antigravity 并行任务：{self.active_count} 个"]
        for s in self.active_sessions[:4]:
            steps = f" ({s.tool_count}步)" if s.tool_count > 0 else ""
            lines.append(f"  • {s.workspace}: {s.activity_label}{steps} [{s.elapsed_text(now)}]")
        if self.active_count > 4:
            lines.append(f"  • … 另有 {self.active_count - 4} 个进行中")
        return lines


def read_agy_snapshot(
    state_path: Path | None = None,
    *,
    now: float | None = None,
    stale_timeout_sec: float = SESSION_TTL_SEC,
) -> AgySnapshot:
    """Read and filter active Antigravity sessions from agy_sessions.json."""
    target = state_path or default_state_file()
    if not target.is_file():
        return AgySnapshot()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AgySnapshot()

    if not isinstance(raw, dict):
        return AgySnapshot()

    cur = float(now if now is not None else time.time())
    raw_sessions = raw.get("sessions")
    active_list: list[AgySessionInfo] = []
    if isinstance(raw_sessions, dict):
        for sid, rec in raw_sessions.items():
            if not isinstance(rec, dict):
                continue
            updated_at = float(rec.get("updated_at", 0.0))
            if not rec.get("active"):
                continue
            if cur - updated_at > stale_timeout_sec:
                continue
            active_list.append(
                AgySessionInfo(
                    conversation_id=str(rec.get("conversation_id") or sid),
                    workspace=str(rec.get("workspace") or "Antigravity"),
                    activity=str(rec.get("activity") or "thinking"),
                    tool=str(rec.get("tool") or ""),
                    tool_count=int(rec.get("tool_count", 0)),
                    active=True,
                    started_at=float(rec.get("started_at", updated_at)),
                    updated_at=updated_at,
                    error=bool(rec.get("error", False)),
                    termination_reason=str(rec.get("termination_reason") or ""),
                )
            )

    # Most recently active conversation first
    active_list.sort(key=lambda s: s.updated_at, reverse=True)
    last_event = raw.get("last_event") if isinstance(raw.get("last_event"), dict) else None
    return AgySnapshot(
        active_sessions=tuple(active_list),
        last_event=last_event,
        updated_at=float(raw.get("updated_at", 0.0)),
    )
