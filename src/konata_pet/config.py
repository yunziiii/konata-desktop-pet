"""Persistent user configuration for Konata Desktop Pet."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def default_config_dir() -> Path:
    """Return the per-user configuration directory."""
    return Path.home() / ".konata_desktop_pet"


def default_config_path() -> Path:
    """Return the default settings JSON path."""
    return default_config_dir() / "settings.json"


def default_tasks_file_path() -> Path:
    """Return the JSON status file path watched for external active task updates."""
    return default_config_dir() / "tasks.json"


def user_characters_dir() -> Path:
    """Return the optional user-level directory for custom character packs."""
    return default_config_dir() / "characters"


@dataclass
class PetSettings:
    """Serializable user preferences."""

    character_id: str = "konata_winter"
    scale: float = 1.0  # Multiplier on character default_size (0.5 .. 2.0)
    always_on_top: bool = True
    gravity_enabled: bool = True
    auto_behavior: bool = True
    show_bubbles: bool = True
    show_task_hud: bool = True
    walk_speed_multiplier: float = 1.0
    bubble_duration_sec: float = 4.2
    pomodoro_work_min: int = 25
    pomodoro_break_min: int = 5
    stretch_reminder_enabled: bool = False
    stretch_reminder_min: int = 45
    agy_sync_enabled: bool = True
    agy_usage_enabled: bool = True
    agy_usage_interval_min: int = 5
    agy_usage_low_threshold: int = 20
    task_api_enabled: bool = True
    task_api_port: int = 17823
    last_x: int | None = None
    last_y: int | None = None

    def clamp(self) -> None:
        """Ensure numeric settings remain within sane bounds."""
        self.scale = max(0.5, min(2.0, float(self.scale)))
        self.walk_speed_multiplier = max(0.3, min(2.5, float(self.walk_speed_multiplier)))
        self.bubble_duration_sec = max(1.5, min(12.0, float(self.bubble_duration_sec)))
        self.pomodoro_work_min = max(1, min(180, int(self.pomodoro_work_min)))
        self.pomodoro_break_min = max(1, min(60, int(self.pomodoro_break_min)))
        self.stretch_reminder_min = max(5, min(240, int(self.stretch_reminder_min)))
        self.agy_usage_interval_min = max(1, min(60, int(self.agy_usage_interval_min)))
        self.agy_usage_low_threshold = max(0, min(50, int(self.agy_usage_low_threshold)))
        self.task_api_port = max(1024, min(65535, int(self.task_api_port)))

    @classmethod
    def load(cls, path: Path | None = None) -> "PetSettings":
        """Load settings from JSON, falling back to defaults on missing/corrupt files."""
        target = path or default_config_path()
        if not target.exists():
            return cls()
        try:
            raw: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()

        valid_fields = set(cls.__dataclass_fields__.keys())
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        settings = cls(**filtered)
        settings.clamp()
        return settings

    def save(self, path: Path | None = None) -> None:
        """Persist settings atomically to JSON."""
        self.clamp()
        target = path or default_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(target)
