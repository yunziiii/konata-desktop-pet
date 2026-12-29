"""Extensible character pack discovery, manifest parsing, and sprite caching."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PySide6.QtGui import QPixmap

IMAGE_EXTENSIONS = {".png", ".webp", ".bmp", ".jpg", ".jpeg"}


@dataclass(frozen=True)
class ActionSpec:
    """Configuration for a single animation action in a character pack."""

    name: str
    label: str
    fps: float = 6.0
    weight: float = 10.0
    min_duration: float = 4.0
    max_duration: float = 10.0
    autonomous: bool = True
    movable: bool = False
    facing: str = "right"  # "right", "left", or "none"
    anchor: str = "bottom"  # "bottom" or "collar"
    edge_mode: str = "none"  # "none", "climb", or "peek"
    climb_speed: float = 56.0
    baseline_ratio: float | None = None  # Optional per-action override
    scale: float = 1.0  # Per-action visual proportion multiplier
    swing_frames: tuple[int, ...] = field(default_factory=tuple)  # Ordered left-swing -> center -> right-swing frame indices
    task_level: int = 0  # 0 = normal, >=1 = maps to active task count
    frames_dir: str | None = None
    sprite_sheet: str | None = None
    frame_count: int = 0
    dialogues: tuple[str, ...] = field(default_factory=tuple)

    @property
    def frame_interval_ms(self) -> int:
        safe_fps = max(1.0, float(self.fps))
        return max(16, int(round(1000.0 / safe_fps)))


@dataclass
class CharacterPack:
    """Represents a discoverable desktop pet character asset pack."""

    id: str
    name: str
    root_dir: Path
    english_name: str = ""
    series: str = ""
    version: str = "1.0.0"
    description: str = ""
    default_size: int = 220
    baseline_ratio: float = 0.953125
    collar_anchor: tuple[float, float] = (0.5, 0.36)
    default_facing: str = "right"
    walk_speed: float = 68.0
    actions: dict[str, ActionSpec] = field(default_factory=dict)
    events: dict[str, list[str]] = field(default_factory=dict)

    def baseline_for(self, action_name: str) -> float:
        """Return effective foot baseline ratio for a given action."""
        spec = self.actions.get(action_name)
        if spec and spec.baseline_ratio is not None:
            return spec.baseline_ratio
        return self.baseline_ratio

    def scale_for(self, action_name: str) -> float:
        """Return visual proportion multiplier for a given action."""
        spec = self.actions.get(action_name)
        if spec and spec.scale > 0:
            return spec.scale
        return 1.0

    def action_for_task_count(self, active_tasks: int) -> str | None:
        """Return the action name matching active_tasks (e.g. 1->task_1, 2->task_2, 3+->task_3)."""
        if active_tasks <= 0:
            return None
        task_specs = sorted(
            (spec for spec in self.actions.values() if spec.task_level > 0),
            key=lambda s: s.task_level,
        )
        if not task_specs:
            return None
        matched = task_specs[0]
        for spec in task_specs:
            if spec.task_level <= active_tasks:
                matched = spec
        return matched.name

    def task_actions(self) -> list[ActionSpec]:
        """Return all task-workload actions sorted by task_level."""
        return sorted(
            (spec for spec in self.actions.values() if spec.task_level > 0),
            key=lambda s: s.task_level,
        )

    def resolve_frame_paths(self, action_name: str) -> list[Path]:
        """Return ordered frame image paths for an action backed by a directory."""
        spec = self.actions[action_name]
        if not spec.frames_dir:
            return []
        folder = self.root_dir / spec.frames_dir
        if not folder.is_dir():
            return []
        return sorted(
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )

    def resolve_sprite_sheet_path(self, action_name: str) -> Path | None:
        """Return sprite sheet path if the action uses a horizontal strip."""
        spec = self.actions[action_name]
        if not spec.sprite_sheet:
            return None
        path = self.root_dir / spec.sprite_sheet
        return path if path.is_file() else None

    def autonomous_actions(self) -> list[ActionSpec]:
        """Return actions eligible for autonomous behavior selection."""
        return [
            spec for spec in self.actions.values()
            if spec.autonomous and spec.weight > 0
        ]

    def selectable_actions(self) -> list[ActionSpec]:
        """Return non-drag actions suitable for manual selection in the user menu."""
        return [
            spec for spec in self.actions.values()
            if spec.name != "drag" and spec.task_level == 0
        ]

    def pick_dialogue(self, action_name: str, rng: random.Random | None = None) -> str | None:
        """Pick a random dialogue line for an action, if available."""
        spec = self.actions.get(action_name)
        if not spec or not spec.dialogues:
            return None
        chooser = rng or random
        return chooser.choice(spec.dialogues)

    def pick_event_dialogue(self, event_name: str, rng: random.Random | None = None) -> str | None:
        """Pick a random dialogue line for a named event (e.g. greet, poke_sleep)."""
        lines = self.events.get(event_name)
        if not lines:
            return None
        chooser = rng or random
        return chooser.choice(lines)

    @classmethod
    def from_directory(cls, pack_dir: Path) -> "CharacterPack":
        """Load a CharacterPack from a directory containing character.json."""
        manifest_path = pack_dir / "character.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Missing character.json in {pack_dir}")

        raw: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        pack_id = str(raw.get("id") or pack_dir.name)
        collar_raw = raw.get("collar_anchor", [0.5, 0.36])
        collar_anchor = (float(collar_raw[0]), float(collar_raw[1]))

        actions: dict[str, ActionSpec] = {}
        raw_actions: dict[str, Any] = raw.get("actions", {})
        for action_name, cfg in raw_actions.items():
            baseline_override = cfg.get("baseline_ratio")
            swing_raw = cfg.get("swing_frames")
            swing_frames = tuple(int(i) for i in swing_raw) if isinstance(swing_raw, list) else ()
            spec = ActionSpec(
                name=action_name,
                label=str(cfg.get("label", action_name)),
                fps=float(cfg.get("fps", 6.0)),
                weight=float(cfg.get("weight", 10.0)),
                min_duration=float(cfg.get("min_duration", 4.0)),
                max_duration=float(cfg.get("max_duration", 10.0)),
                autonomous=bool(cfg.get("autonomous", True)),
                movable=bool(cfg.get("movable", action_name == "walk")),
                facing=str(cfg.get("facing", raw.get("default_facing", "right"))),
                anchor=str(cfg.get("anchor", "collar" if action_name == "drag" else "bottom")),
                edge_mode=str(cfg.get("edge_mode", "none")),
                climb_speed=float(cfg.get("climb_speed", 56.0)),
                baseline_ratio=float(baseline_override) if baseline_override is not None else None,
                scale=max(0.25, min(2.5, float(cfg.get("scale", 1.0)))),
                swing_frames=swing_frames,
                task_level=int(cfg.get("task_level", 0)),
                frames_dir=cfg.get("frames_dir"),
                sprite_sheet=cfg.get("sprite_sheet"),
                frame_count=int(cfg.get("frame_count", 0)),
                dialogues=tuple(str(d) for d in cfg.get("dialogues", [])),
            )
            has_frames = bool(
                spec.frames_dir
                and (pack_dir / spec.frames_dir).is_dir()
                and any(
                    p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
                    for p in (pack_dir / spec.frames_dir).iterdir()
                )
            )
            has_sheet = bool(spec.sprite_sheet and (pack_dir / spec.sprite_sheet).is_file())
            if has_frames or has_sheet:
                actions[action_name] = spec

        # Auto-discover unlisted folders under frames/ so users can drop in new animations easily
        frames_root = pack_dir / "frames"
        if frames_root.is_dir():
            for child in sorted(frames_root.iterdir()):
                if not child.is_dir() or child.name in actions:
                    continue
                has_images = any(
                    p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
                    for p in child.iterdir()
                )
                if has_images:
                    actions[child.name] = ActionSpec(
                        name=child.name,
                        label=child.name,
                        fps=6.0,
                        weight=10.0,
                        min_duration=5.0,
                        max_duration=12.0,
                        autonomous=child.name != "drag",
                        movable=child.name == "walk",
                        frames_dir=f"frames/{child.name}",
                    )

        if not actions:
            raise ValueError(f"Character pack '{pack_id}' has no valid action frames.")

        events_raw = raw.get("events", {})
        events = {str(k): [str(line) for line in v] for k, v in events_raw.items() if isinstance(v, list)}

        return cls(
            id=pack_id,
            name=str(raw.get("name", pack_id)),
            root_dir=pack_dir,
            english_name=str(raw.get("english_name", "")),
            series=str(raw.get("series", "")),
            version=str(raw.get("version", "1.0.0")),
            description=str(raw.get("description", "")),
            default_size=int(raw.get("default_size", 220)),
            baseline_ratio=float(raw.get("baseline_ratio", 0.953125)),
            collar_anchor=collar_anchor,
            default_facing=str(raw.get("default_facing", "right")),
            walk_speed=float(raw.get("walk_speed", 68.0)),
            actions=actions,
            events=events,
        )


def builtin_characters_dir() -> Path:
    """Resolve the repository's built-in assets/characters directory."""
    pkg_dir = Path(__file__).resolve().parent
    candidates = [
        pkg_dir.parent.parent / "assets" / "characters",
        Path.cwd() / "assets" / "characters",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def discover_character_packs(search_dirs: list[Path] | None = None) -> dict[str, CharacterPack]:
    """Scan directories for character packs containing character.json."""
    dirs = search_dirs if search_dirs is not None else [builtin_characters_dir()]
    packs: dict[str, CharacterPack] = {}
    for base in dirs:
        if not base or not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            if not (entry / "character.json").is_file():
                continue
            try:
                pack = CharacterPack.from_directory(entry)
                packs[pack.id] = pack
            except (OSError, ValueError, json.JSONDecodeError):
                continue
    return packs


class SpriteFrameCache:
    """Loads, slices, scales-by-height (preserving aspect ratio), and mirrors QPixmaps."""

    def __init__(self, pack: CharacterPack) -> None:
        self.pack = pack
        # Key: (action_name, target_height, flipped) -> list[QPixmap]
        self._cache: dict[tuple[str, int, bool], list[QPixmap]] = {}
        self._raw_frames: dict[str, list[QPixmap]] = {}

    def clear(self) -> None:
        self._cache.clear()
        self._raw_frames.clear()

    def _load_raw_frames(self, action_name: str) -> list[QPixmap]:
        if action_name in self._raw_frames:
            return self._raw_frames[action_name]

        from PySide6.QtGui import QPixmap

        frames: list[QPixmap] = []
        spec = self.pack.actions[action_name]

        paths = self.pack.resolve_frame_paths(action_name)
        if paths:
            for path in paths:
                pm = QPixmap(str(path))
                if not pm.isNull():
                    frames.append(pm)
        else:
            sheet_path = self.pack.resolve_sprite_sheet_path(action_name)
            if sheet_path is not None:
                sheet = QPixmap(str(sheet_path))
                if not sheet.isNull():
                    count = spec.frame_count
                    if count <= 0:
                        count = max(1, sheet.width() // max(1, sheet.height()))
                    frame_w = sheet.width() // count
                    frame_h = sheet.height()
                    for idx in range(count):
                        frames.append(sheet.copy(idx * frame_w, 0, frame_w, frame_h))

        self._raw_frames[action_name] = frames
        return frames

    def get_frames(self, action_name: str, target_height: int, flipped: bool = False) -> list[QPixmap]:
        """Return height-scaled (preserving wide frames like 640x512) QPixmaps."""
        key = (action_name, target_height, flipped)
        if key in self._cache:
            return self._cache[key]

        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap, QTransform

        raw = self._load_raw_frames(action_name)
        result: list[QPixmap] = []
        flip_transform = QTransform().scale(-1.0, 1.0)

        for pm in raw:
            scaled = pm.scaledToHeight(
                target_height,
                Qt.TransformationMode.SmoothTransformation,
            )
            if flipped:
                scaled = scaled.transformed(flip_transform, Qt.TransformationMode.SmoothTransformation)
            result.append(scaled)

        self._cache[key] = result
        return result

    def get_frame_size(self, action_name: str, target_height: int) -> tuple[int, int]:
        """Return scaled (width, height) for the given action at target_height."""
        frames = self.get_frames(action_name, target_height, flipped=False)
        if frames:
            return (frames[0].width(), frames[0].height())
        return (target_height, target_height)

    def get_icon_pixmap(self, size: int = 64) -> QPixmap:
        """Return a representative pixmap for tray/window icon."""
        preferred = "idle" if "idle" in self.pack.actions else next(iter(self.pack.actions))
        frames = self.get_frames(preferred, size, flipped=False)
        if frames:
            return frames[0]
        from PySide6.QtGui import QPixmap
        return QPixmap(size, size)
