"""Antigravity (`agy usage --json`) quota parser, cache, and async Qt poller."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def default_usage_cache_path() -> Path:
    return Path.home() / ".konata_desktop_pet" / "agy_usage_cache.json"


def find_agy_executable(custom_path: str = "") -> str | None:
    """Locate the official `agy` CLI executable."""
    if custom_path:
        p = Path(custom_path).expanduser()
        if p.is_file():
            return str(p)

    found = shutil.which("agy")
    if found:
        return found

    candidates = [
        Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe",
        Path.home() / ".local" / "bin" / "agy",
        Path("/usr/local/bin/agy"),
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def parse_rfc3339_utc(raw: str) -> datetime | None:
    """Parse an ISO-8601 / RFC3339 UTC timestamp string."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    try:
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def format_reset_countdown(reset_time: str, now_utc: datetime | None = None) -> str:
    """Format remaining time until quota reset in concise Chinese."""
    target = parse_rfc3339_utc(reset_time)
    if target is None:
        return ""
    cur = now_utc or datetime.now(timezone.utc)
    delta_sec = int((target - cur).total_seconds())
    if delta_sec <= 0:
        return "即将重置"
    days, rem = divmod(delta_sec, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days > 0:
        return f"{days}天{hours}小时后重置"
    if hours > 0:
        return f"{hours}小时{minutes}分后重置"
    return f"{max(1, minutes)}分钟后重置"


WINDOW_LABELS = {
    "5h": "5小时额度",
    "weekly": "每周额度",
    "daily": "每日额度",
    "monthly": "每月额度",
}


@dataclass(frozen=True)
class QuotaBucket:
    """Single quota bucket (e.g., gemini-5h or gemini-weekly)."""

    id: str
    name: str
    window: str
    remaining_fraction: float  # 0.0 .. 1.0
    reset_time: str = ""
    description: str = ""

    @property
    def percent(self) -> int:
        return max(0, min(100, int(round(self.remaining_fraction * 100))))

    @property
    def short_window_label(self) -> str:
        return WINDOW_LABELS.get(self.window.lower(), self.window or self.name)

    def reset_label(self, now_utc: datetime | None = None) -> str:
        return format_reset_countdown(self.reset_time, now_utc=now_utc)


@dataclass(frozen=True)
class QuotaGroup:
    """Model family quota group (e.g., Gemini Models, Claude and GPT models)."""

    name: str
    description: str = ""
    buckets: tuple[QuotaBucket, ...] = field(default_factory=tuple)

    @property
    def short_name(self) -> str:
        low = self.name.lower()
        if "gemini" in low:
            return "Gemini"
        if "claude" in low or "gpt" in low:
            return "Claude/GPT"
        return self.name[:16]


@dataclass(frozen=True)
class AgyUsageSnapshot:
    """Structured snapshot parsed from `agy usage --json`."""

    groups: tuple[QuotaGroup, ...] = field(default_factory=tuple)
    summary_text: str = ""
    description: str = ""
    fetched_at: float = 0.0
    error: str = ""

    @property
    def is_valid(self) -> bool:
        return not self.error and (bool(self.groups) or bool(self.summary_text))

    def all_buckets(self) -> list[tuple[QuotaGroup, QuotaBucket]]:
        return [(g, b) for g in self.groups for b in g.buckets]

    def compact_summary(self) -> str:
        """One-line summary for tray tooltip or menu header."""
        if self.error:
            return f"查询失败 ({self.error})"
        if not self.groups:
            return self.summary_text.splitlines()[0][:64] if self.summary_text else "暂无数据"

        parts: list[str] = []
        for grp in self.groups:
            if not grp.buckets:
                continue
            b_parts = []
            for b in grp.buckets:
                tag = "5h" if b.window == "5h" else ("周" if b.window == "weekly" else b.window)
                b_parts.append(f"{tag} {b.percent}%")
            parts.append(f"{grp.short_name}: {' / '.join(b_parts)}")
        return " | ".join(parts)

    def menu_lines(self, now_utc: datetime | None = None) -> list[str]:
        """Readable per-group lines for the right-click submenu."""
        if self.error:
            return [f"⚠ 查询失败：{self.error}"]
        if not self.groups:
            return [line for line in self.summary_text.splitlines()[:4] if line.strip()] or ["暂无额度数据"]

        lines: list[str] = []
        for grp in self.groups:
            for b in grp.buckets:
                reset = b.reset_label(now_utc)
                reset_suffix = f" ({reset})" if reset else ""
                icon = "🟢" if b.percent >= 50 else ("🟡" if b.percent >= 20 else "🔴")
                lines.append(f"{icon} {grp.short_name} {b.short_window_label}：{b.percent}%{reset_suffix}")
        return lines

    def to_cache_dict(self) -> dict[str, Any]:
        return {
            "fetched_at": self.fetched_at,
            "summary_text": self.summary_text,
            "description": self.description,
            "groups": [
                {
                    "name": g.name,
                    "description": g.description,
                    "buckets": [
                        {
                            "id": b.id,
                            "name": b.name,
                            "window": b.window,
                            "remaining_fraction": b.remaining_fraction,
                            "reset_time": b.reset_time,
                            "description": b.description,
                        }
                        for b in g.buckets
                    ],
                }
                for g in self.groups
            ],
        }

    @classmethod
    def from_cache_dict(cls, raw: dict[str, Any]) -> "AgyUsageSnapshot":
        groups: list[QuotaGroup] = []
        for g in raw.get("groups", []) or []:
            if not isinstance(g, dict):
                continue
            buckets = _parse_buckets(g.get("buckets", []))
            groups.append(
                QuotaGroup(
                    name=str(g.get("name") or "Quota"),
                    description=str(g.get("description") or ""),
                    buckets=tuple(buckets),
                )
            )
        return cls(
            groups=tuple(groups),
            summary_text=str(raw.get("summary_text") or ""),
            description=str(raw.get("description") or ""),
            fetched_at=float(raw.get("fetched_at") or 0.0),
        )


def _parse_buckets(raw_buckets: Any) -> list[QuotaBucket]:
    buckets: list[QuotaBucket] = []
    if not isinstance(raw_buckets, list):
        return buckets
    for b in raw_buckets:
        if not isinstance(b, dict):
            continue
        frac_val = b.get("remaining_fraction")
        if frac_val is None:
            continue
        try:
            frac = max(0.0, min(1.0, float(frac_val)))
        except (TypeError, ValueError):
            continue
        buckets.append(
            QuotaBucket(
                id=str(b.get("id") or b.get("name") or "bucket"),
                name=str(b.get("name") or b.get("id") or "Quota"),
                window=str(b.get("window") or ""),
                remaining_fraction=frac,
                reset_time=str(b.get("reset_time") or ""),
                description=str(b.get("description") or ""),
            )
        )
    # Show 5h (short-term) before weekly for quick scanning
    order = {"5h": 0, "daily": 1, "weekly": 2, "monthly": 3}
    buckets.sort(key=lambda item: (order.get(item.window.lower(), 9), item.id))
    return buckets


def parse_agy_usage_json(raw_output: str, *, fetched_at: float | None = None) -> AgyUsageSnapshot:
    """Parse stdout from `agy usage --json` into an AgyUsageSnapshot."""
    ts = float(fetched_at if fetched_at is not None else time.time())
    text = (raw_output or "").strip()
    if not text:
        return AgyUsageSnapshot(fetched_at=ts, error="empty output")

    # Tolerate any leading non-JSON lines before the JSON object
    start_idx = text.find("{")
    if start_idx > 0:
        text = text[start_idx:]

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return AgyUsageSnapshot(fetched_at=ts, error=f"invalid JSON: {exc.msg}")

    if not isinstance(payload, dict):
        return AgyUsageSnapshot(fetched_at=ts, error="unexpected payload type")

    status = str(payload.get("status") or "").upper()
    if status and status != "SUCCESS":
        err_msg = str(payload.get("error") or payload.get("response") or status)
        return AgyUsageSnapshot(fetched_at=ts, error=err_msg[:120])

    cmd = payload.get("command") if isinstance(payload.get("command"), dict) else {}
    data = cmd.get("data") if isinstance(cmd.get("data"), dict) else {}
    raw_groups = data.get("groups")

    groups: list[QuotaGroup] = []
    if isinstance(raw_groups, list):
        for g in raw_groups:
            if not isinstance(g, dict):
                continue
            buckets = _parse_buckets(g.get("buckets", []))
            groups.append(
                QuotaGroup(
                    name=str(g.get("name") or "Quota"),
                    description=str(g.get("description") or ""),
                    buckets=tuple(buckets),
                )
            )

    summary_text = str(payload.get("response") or "").strip()
    description = str(data.get("description") or "").strip()
    return AgyUsageSnapshot(
        groups=tuple(groups),
        summary_text=summary_text,
        description=description,
        fetched_at=ts,
    )


def fetch_agy_usage_blocking(
    *,
    agy_path: str = "",
    timeout_sec: float = 90.0,
) -> AgyUsageSnapshot:
    """Run `agy usage --json` synchronously and parse the result."""
    exe = find_agy_executable(agy_path)
    if not exe:
        return AgyUsageSnapshot(fetched_at=time.time(), error="未找到 agy CLI")

    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout_sec,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW

    try:
        proc = subprocess.run([exe, "usage", "--json"], **kwargs)
    except subprocess.TimeoutExpired:
        return AgyUsageSnapshot(fetched_at=time.time(), error="查询超时")
    except OSError as exc:
        return AgyUsageSnapshot(fetched_at=time.time(), error=str(exc))

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        return AgyUsageSnapshot(fetched_at=time.time(), error=err[:120])

    return parse_agy_usage_json(proc.stdout)


def load_cached_usage(cache_path: Path | None = None) -> AgyUsageSnapshot | None:
    target = cache_path or default_usage_cache_path()
    if not target.is_file():
        return None
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            snap = AgyUsageSnapshot.from_cache_dict(raw)
            return snap if snap.is_valid else None
    except (OSError, json.JSONDecodeError):
        return None
    return None


def save_cached_usage(snapshot: AgyUsageSnapshot, cache_path: Path | None = None) -> None:
    if not snapshot.is_valid:
        return
    target = cache_path or default_usage_cache_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(snapshot.to_cache_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
    except OSError:
        pass


def create_usage_poller(
    *,
    enabled: bool = True,
    interval_minutes: int = 5,
    cache_path: Path | None = None,
    parent=None,
):
    """Create a Qt QObject poller that queries `agy usage --json` in a background thread."""
    from PySide6.QtCore import QObject, QTimer, Signal

    class AgyUsagePoller(QObject):
        usage_updated = Signal(object)  # Emits AgyUsageSnapshot
        refresh_state_changed = Signal(bool)  # True when fetching

        def __init__(self, p=None) -> None:
            super().__init__(p)
            self._enabled = enabled
            self._interval_ms = max(60_000, int(interval_minutes) * 60_000)
            self._cache_path = cache_path or default_usage_cache_path()
            self._is_fetching = False
            self._last_trigger_ts: float = 0.0
            self.latest_snapshot: AgyUsageSnapshot = load_cached_usage(self._cache_path) or AgyUsageSnapshot()

            self._timer = QTimer(self)
            self._timer.setInterval(self._interval_ms)
            self._timer.timeout.connect(self.refresh_async)
            if self._enabled:
                self._timer.start()
                # Delayed first fetch so startup stays instantaneous
                QTimer.singleShot(3000, self.refresh_async)

        @property
        def is_fetching(self) -> bool:
            return self._is_fetching

        def configure(self, *, enabled: bool, interval_minutes: int) -> None:
            self._enabled = enabled
            self._interval_ms = max(60_000, int(interval_minutes) * 60_000)
            self._timer.setInterval(self._interval_ms)
            if enabled:
                if not self._timer.isActive():
                    self._timer.start()
                    self.refresh_async()
            else:
                self._timer.stop()

        def refresh_debounced(self, min_gap_sec: float = 60.0) -> None:
            """Refresh after an AGY turn completes, throttled to avoid excess CLI calls."""
            if not self._enabled or self._is_fetching:
                return
            if time.monotonic() - self._last_trigger_ts < min_gap_sec:
                return
            self.refresh_async()

        def refresh_async(self) -> None:
            if self._is_fetching:
                return
            self._is_fetching = True
            self._last_trigger_ts = time.monotonic()
            self.refresh_state_changed.emit(True)

            def _worker() -> None:
                snap = fetch_agy_usage_blocking()
                if snap.is_valid:
                    save_cached_usage(snap, self._cache_path)
                    self.latest_snapshot = snap
                elif not self.latest_snapshot.is_valid:
                    self.latest_snapshot = snap
                self._is_fetching = False
                self.refresh_state_changed.emit(False)
                self.usage_updated.emit(snap)

            threading.Thread(target=_worker, daemon=True).start()

    return AgyUsagePoller(parent)
