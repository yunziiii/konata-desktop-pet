"""Main frameless translucent desktop pet window."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from .agy_integration import (
    AgySnapshot,
    install_agy_hook,
    is_agy_hook_installed,
    uninstall_agy_hook,
)
from .agy_usage import AgyUsageSnapshot, create_usage_poller
from .bubble import SpeechBubbleWidget
from .character_pack import (
    CharacterPack,
    SpriteFrameCache,
    builtin_characters_dir,
    discover_character_packs,
)
from .config import PetSettings, default_tasks_file_path, user_characters_dir
from .physics import DragPendulum, PetPhysics, ScreenBounds
from .pomodoro import create_pomodoro_controller
from .settings_dialog import SettingsDialog
from .state_machine import BehaviorStateMachine, StateTransition
from .task_hud import TaskHudWidget
from .task_monitor import create_task_status_bridge
from .tray_menu import PetTrayManager, build_pet_menu
from .usage_dialog import UsageDialog


class DesktopPetWindow(QWidget):
    """Frameless, per-pixel translucent desktop pet with smooth animations, edge climb/peek & AGY task HUD."""

    DRAG_THRESHOLD_PX = 4
    EDGE_GRAB_MARGIN_PX = 20
    BIG_JOB_TOOLS = 8
    TICK_MS = 16  # ~60 FPS movement & physics loop

    def __init__(
        self,
        settings: PetSettings,
        packs: dict[str, CharacterPack],
        config_path: Path | None = None,
        enable_task_bridge: bool = True,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.packs = packs
        self.config_path = config_path

        if settings.character_id in packs:
            self.pack = packs[settings.character_id]
        else:
            self.pack = next(iter(packs.values()))
            self.settings.character_id = self.pack.id

        self.sprite_cache = SpriteFrameCache(self.pack)
        self.fsm = BehaviorStateMachine(self.pack, auto_behavior=settings.auto_behavior)
        self.physics = PetPhysics()
        self.drag_pendulum = DragPendulum()

        # Position stored in floats for silky sub-pixel walking, climbing & gravity
        self._pos_x: float = 0.0
        self._pos_y: float = 0.0
        self._frame_index: int = 0
        self._current_frames: list[QPixmap] = []

        # Mouse interaction state
        self._mouse_pressed: bool = False
        self._dragging: bool = False
        self._press_global_pos = QPointF()
        self._drag_offset = QPointF()
        self._collar_lerp_t: float = 1.0
        self._drag_start_offset = QPointF()
        self._prev_drag_cursor_x: float | None = None
        self._last_tick_time: float = time.monotonic()

        # AGY live task & usage tracking state
        self._last_agy_count: int = 0
        self._last_agy_event_ts: float = 0.0
        self._usage_dialog: UsageDialog | None = None
        self._warned_low_buckets: set[str] = set()

        # Floating speech bubble & task progress HUD pill
        self.bubble = SpeechBubbleWidget()
        self.bubble.set_always_on_top(settings.always_on_top)

        self.task_hud = TaskHudWidget()
        self.task_hud.set_always_on_top(settings.always_on_top)

        # Pomodoro & stretch reminder controller
        self.pomodoro = create_pomodoro_controller(
            work_minutes=settings.pomodoro_work_min,
            break_minutes=settings.pomodoro_break_min,
            stretch_enabled=settings.stretch_reminder_enabled,
            stretch_minutes=settings.stretch_reminder_min,
            parent=self,
        )
        self.pomodoro.work_started.connect(self._on_pomodoro_work_started)
        self.pomodoro.work_finished.connect(self._on_pomodoro_work_finished)
        self.pomodoro.break_finished.connect(self._on_pomodoro_break_finished)
        self.pomodoro.stretch_due.connect(self._on_stretch_due)

        # External task status bridge (Antigravity hook watcher + tasks.json + localhost HTTP API)
        self.task_bridge = create_task_status_bridge(
            default_tasks_file_path(),
            agy_sync_enabled=enable_task_bridge and settings.agy_sync_enabled,
            http_enabled=enable_task_bridge and settings.task_api_enabled,
            http_port=settings.task_api_port,
            parent=self,
        )
        self.task_bridge.tasks_updated.connect(self._on_external_tasks_updated)
        self.task_bridge.agy_snapshot_updated.connect(self._on_agy_snapshot_updated)

        # Antigravity usage / quota async poller (`agy usage --json`)
        self.usage_poller = create_usage_poller(
            enabled=enable_task_bridge and settings.agy_usage_enabled,
            interval_minutes=settings.agy_usage_interval_min,
            parent=self,
        )
        self.usage_poller.usage_updated.connect(self._on_agy_usage_updated)
        self.usage_poller.refresh_state_changed.connect(self._on_usage_refresh_state_changed)

        # Window attributes for true per-pixel alpha transparency
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._apply_window_flags(show_again=False)
        self.setWindowTitle(f"Konata Desktop Pet — {self.pack.name}")

        # Timers (initialize before sizing/animation sync)
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._advance_frame)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(self.TICK_MS)
        self._tick_timer.timeout.connect(self._on_tick)

        # Size and initial placement on taskbar
        self._sync_window_size(anchor_feet=False)
        self._place_initial_position()

        # System tray
        self.tray_manager = PetTrayManager(self)
        self.pomodoro.status_changed.connect(self.tray_manager.refresh_tooltip)

        # Kick off initial idle animation & greeting
        self._sync_animation(reset_frame=True)
        self._tick_timer.start()
        QTimer.singleShot(500, self._show_greeting)

    # ------------------------------------------------------------------
    # Geometry & Screen Helpers
    # ------------------------------------------------------------------
    @property
    def base_target_height(self) -> int:
        return max(96, int(round(self.pack.default_size * self.settings.scale)))

    @property
    def target_height(self) -> int:
        """Per-action calibrated target height so Konata keeps consistent character proportions."""
        return max(72, int(round(self.base_target_height * self.pack.scale_for(self.fsm.current_action))))

    @property
    def target_size(self) -> int:
        return self.target_height

    @property
    def current_baseline_ratio(self) -> float:
        return self.pack.baseline_for(self.fsm.current_action)

    def _current_screen_rect(self) -> QRect:
        center = self.frameGeometry().center()
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def _current_bounds(self) -> ScreenBounds:
        rect = self._current_screen_rect()
        return ScreenBounds(
            left=rect.left(),
            top=rect.top(),
            right=rect.right(),
            bottom=rect.bottom(),
        )

    def _detect_near_edge(self, bounds: ScreenBounds) -> str | None:
        if self._pos_x <= bounds.left + self.EDGE_GRAB_MARGIN_PX:
            return "left"
        if self._pos_x + self.width() >= bounds.right - self.EDGE_GRAB_MARGIN_PX:
            return "right"
        return None

    def _prefer_right_edge(self) -> bool:
        bounds = self._current_bounds()
        center_x = self._pos_x + self.width() * 0.5
        mid_x = (bounds.left + bounds.right) * 0.5
        return center_x >= mid_x

    def _apply_window_flags(self, *, show_again: bool = True) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.settings.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.bubble.set_always_on_top(self.settings.always_on_top)
        self.task_hud.set_always_on_top(self.settings.always_on_top)
        if show_again:
            self.show()

    def _sync_window_size(self, *, anchor_feet: bool = True, snap_edge: str | None = None) -> None:
        """Resize window to match current action's aspect ratio (e.g. 512x512 or 640x512)."""
        old_w, old_h = self.width(), self.height()
        new_w, new_h = self.sprite_cache.get_frame_size(self.fsm.current_action, self.target_height)
        size_changed = (old_w != new_w or old_h != new_h)
        if size_changed:
            self.setFixedSize(new_w, new_h)

        if anchor_feet and old_w > 0 and old_h > 0:
            bounds = self._current_bounds()
            baseline = self.current_baseline_ratio
            if self._dragging:
                # Keep collar / cursor anchored smoothly without snapping to taskbar when resizing into drag!
                if size_changed:
                    collar_x = new_w * self.pack.collar_anchor[0]
                    collar_y = new_h * self.pack.collar_anchor[1]
                    cursor = self.cursor().pos()
                    self._pos_x = cursor.x() - collar_x
                    self._pos_y = cursor.y() - collar_y
                    self._drag_offset = QPointF(collar_x, collar_y)
                    self._drag_start_offset = QPointF(collar_x, collar_y)
                    self._collar_lerp_t = 1.0
                    self._commit_position()
                return

            if snap_edge == "left":
                self._pos_x = float(bounds.left)
            elif snap_edge == "right":
                self._pos_x = float(bounds.right - new_w + 1)
            elif size_changed:
                old_foot_x = self._pos_x + old_w * 0.5
                self._pos_x = bounds.clamp_x(old_foot_x - new_w * 0.5, new_w)

            if self.fsm.is_climbing:
                min_y = float(bounds.top + 12)
                max_y = float(bounds.ground_window_y(new_h, baseline))
                self._pos_y = max(min_y, min(max_y, self._pos_y))
            elif self.settings.gravity_enabled and not self._dragging and not self.physics.is_falling:
                self._pos_y = float(bounds.ground_window_y(new_h, baseline))
            elif size_changed:
                old_foot_y = self._pos_y + old_h * baseline
                self._pos_y = old_foot_y - new_h * baseline

            self._commit_position()

    def _snap_to_edge(self, edge: str) -> None:
        """Snap flush (0px gap) to left or right screen edge."""
        bounds = self._current_bounds()
        if edge == "left":
            self._pos_x = float(bounds.left)
        else:
            self._pos_x = float(bounds.right - self.width() + 1)

        ground_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
        if self.fsm.is_edge_peeking and self.settings.gravity_enabled:
            self._pos_y = ground_y
        elif self.fsm.is_climbing:
            min_y = float(bounds.top + 12)
            self._pos_y = max(min_y, min(ground_y, self._pos_y))
        self._commit_position()

    def _place_initial_position(self) -> None:
        bounds = self._current_bounds()
        ground_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
        if self.settings.last_x is not None and self.settings.last_y is not None:
            self._pos_x = bounds.clamp_x(float(self.settings.last_x), self.width())
            if self.settings.gravity_enabled:
                self._pos_y = ground_y
            else:
                self._pos_y = max(float(bounds.top), min(ground_y, float(self.settings.last_y)))
        else:
            self._pos_x = bounds.clamp_x(float(bounds.right - self.width() - 96), self.width())
            self._pos_y = ground_y
        self._commit_position()

    def _bubble_anchor_rect(self) -> QRect:
        """Anchor speech bubble above Task HUD when visible so they never overlap."""
        pet_rect = self.frameGeometry()
        if self.task_hud.isVisible():
            return QRect(
                pet_rect.left(),
                pet_rect.top() - self.task_hud.height() - 4,
                pet_rect.width(),
                pet_rect.height(),
            )
        return pet_rect

    def _commit_position(self) -> None:
        self.move(int(round(self._pos_x)), int(round(self._pos_y)))
        screen_rect = self._current_screen_rect()
        if self.task_hud.isVisible():
            self.task_hud.reposition_near(self.frameGeometry(), screen_rect)
        if self.bubble.isVisible():
            self.bubble.reposition_above(self._bubble_anchor_rect(), screen_rect)

    def _show_greeting(self) -> None:
        greet = self.pack.pick_event_dialogue("greet")
        if greet:
            self.say(greet)

    # ------------------------------------------------------------------
    # Animation & Rendering
    # ------------------------------------------------------------------
    def _should_flip_horizontally(self) -> bool:
        spec = self.fsm.current_spec
        if spec.facing == "none":
            return False
        if spec.facing == "left":
            return self.fsm.facing_right
        return not self.fsm.facing_right

    def _is_directional_drag_active(self) -> bool:
        return (self._dragging or self.physics.is_falling) and bool(self.fsm.current_spec.swing_frames)

    def _sync_animation(self, *, reset_frame: bool = False) -> None:
        spec = self.fsm.current_spec
        flipped = self._should_flip_horizontally()
        self._current_frames = self.sprite_cache.get_frames(
            spec.name,
            self.target_height,
            flipped=flipped,
        )
        if reset_frame or self._frame_index >= max(1, len(self._current_frames)):
            if self._is_directional_drag_active():
                self._frame_index = self.drag_pendulum.select_frame(spec.swing_frames)
            else:
                self._frame_index = 0

        if self._is_directional_drag_active():
            self._anim_timer.stop()
        else:
            interval = spec.frame_interval_ms
            if self._anim_timer.interval() != interval or not self._anim_timer.isActive():
                self._anim_timer.start(interval)
        self.update()

    def _advance_frame(self) -> None:
        if not self._current_frames or self._is_directional_drag_active():
            return
        self._frame_index = (self._frame_index + 1) % len(self._current_frames)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._current_frames:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        frame = self._current_frames[self._frame_index % len(self._current_frames)]
        draw_x = (self.width() - frame.width()) // 2
        draw_y = (self.height() - frame.height()) // 2

        # Add a gentle collar-pivoted tilt while swinging fast during directional drag
        if self._is_directional_drag_active() and abs(self.drag_pendulum.angle) > 0.12:
            pivot_x = self.width() * self.pack.collar_anchor[0]
            pivot_y = self.height() * self.pack.collar_anchor[1]
            # Negative angle = legs swing left (clockwise +deg in screen coords); positive = legs swing right (-deg)
            tilt_deg = -self.drag_pendulum.angle * 7.5
            painter.translate(pivot_x, pivot_y)
            painter.rotate(tilt_deg)
            painter.translate(-pivot_x, -pivot_y)

        painter.drawPixmap(draw_x, draw_y, frame)

    # ------------------------------------------------------------------
    # Main Simulation Loop (60Hz)
    # ------------------------------------------------------------------
    def _apply_transition(self, transition: StateTransition | None, *, reset_frame: bool = True) -> None:
        if transition is None:
            return
        was_climbing_high = False
        bounds = self._current_bounds()
        ground_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
        if not self.fsm.is_climbing and not self._dragging and not self.physics.is_falling:
            if self.settings.gravity_enabled and self._pos_y < ground_y - 12.0:
                was_climbing_high = True

        self._sync_window_size(anchor_feet=(not was_climbing_high), snap_edge=transition.snap_edge)
        if transition.snap_edge in ("left", "right"):
            self._snap_to_edge(transition.snap_edge)

        self._sync_animation(reset_frame=reset_frame)
        if transition.dialogue:
            self.say(transition.dialogue)

        if was_climbing_high:
            hop_vx = -95.0 if self.fsm.facing_right else 95.0
            self.physics.start_fall(self._pos_y, vx=hop_vx, vy=-80.0)
            self.fsm.is_falling = True

    def _on_tick(self) -> None:
        now = time.monotonic()
        dt = max(0.001, min(0.05, now - self._last_tick_time))
        self._last_tick_time = now

        if not self.isVisible():
            return

        if self._dragging:
            cursor = self.cursor().pos()
            if self._collar_lerp_t < 1.0:
                self._collar_lerp_t = min(1.0, self._collar_lerp_t + dt * 10.0)
                collar_x = self.width() * self.pack.collar_anchor[0]
                collar_y = self.height() * self.pack.collar_anchor[1]
                t = 1.0 - (1.0 - self._collar_lerp_t) ** 3
                cur_ox = self._drag_start_offset.x() + (collar_x - self._drag_start_offset.x()) * t
                cur_oy = self._drag_start_offset.y() + (collar_y - self._drag_start_offset.y()) * t
                self._drag_offset = QPointF(cur_ox, cur_oy)
                self._pos_x = cursor.x() - self._drag_offset.x()
                self._pos_y = cursor.y() - self._drag_offset.y()
                self._commit_position()

            # Directional drag pendulum: moving right swings legs left, moving left swings legs right!
            drag_vx = 0.0
            if self._prev_drag_cursor_x is not None:
                drag_vx = (float(cursor.x()) - self._prev_drag_cursor_x) / dt
            self._prev_drag_cursor_x = float(cursor.x())
            if self.fsm.current_spec.swing_frames:
                self.drag_pendulum.step(drag_vx, dt)
                self._frame_index = self.drag_pendulum.select_frame(self.fsm.current_spec.swing_frames)
                self.update()
            return

        bounds = self._current_bounds()

        if self.physics.is_falling:
            step = self.physics.step(
                self._pos_x,
                self._pos_y,
                dt,
                self.width(),
                self.height(),
                self.current_baseline_ratio,
                bounds,
            )
            self._pos_x = step.x
            self._pos_y = step.y
            if self.fsm.current_spec.swing_frames:
                self.drag_pendulum.step(self.physics.vx, dt)
                self._frame_index = self.drag_pendulum.select_frame(self.fsm.current_spec.swing_frames)
                self.update()
            self._commit_position()
            if step.landed:
                self.drag_pendulum.reset()
                self._apply_transition(self.fsm.on_landed(step.fall_distance))
                self._save_position()
            return

        if self.fsm.is_climbing:
            climb_speed = self.fsm.current_spec.climb_speed * self.settings.walk_speed_multiplier
            direction = -1.0 if self.fsm.climb_up else 1.0
            min_y = float(bounds.top + 16)
            max_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
            next_y = self._pos_y + direction * climb_speed * dt
            if next_y <= min_y:
                next_y = min_y
                self.fsm.climb_up = False
            elif next_y >= max_y:
                next_y = max_y
                self.fsm.climb_up = True

            self._pos_y = next_y
            self._pos_x = float(bounds.right - self.width() + 1) if self.fsm.facing_right else float(bounds.left)
            self._commit_position()

        elif self.fsm.is_walking:
            speed = self.pack.walk_speed * self.settings.walk_speed_multiplier
            direction = 1.0 if self.fsm.facing_right else -1.0
            next_x = self._pos_x + direction * speed * dt
            min_x = float(bounds.left)
            max_x = float(max(bounds.left, bounds.right - self.width()))

            hit_left = next_x <= min_x
            hit_right = next_x >= max_x
            if hit_left or hit_right:
                self._pos_x = min_x if hit_left else max_x
                edge_transition = self.fsm.on_reach_screen_edge(at_right_edge=hit_right)
                if edge_transition is not None:
                    self._apply_transition(edge_transition)
                    return
                self._sync_animation(reset_frame=False)
            else:
                self._pos_x = next_x

            if self.settings.gravity_enabled:
                self._pos_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
            self._commit_position()

        near_edge = self._detect_near_edge(bounds)
        transition = self.fsm.tick(dt, near_edge=near_edge)
        if transition is not None:
            self._apply_transition(transition)

    # ------------------------------------------------------------------
    # Mouse Interactions
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._mouse_pressed = True
            self._dragging = False
            self._press_global_pos = event.globalPosition()
            self._drag_offset = event.position()
            self._drag_start_offset = event.position()
            self.physics.reset_drag()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            menu = build_pet_menu(self, self)
            menu.exec(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self._mouse_pressed or not (event.buttons() & Qt.MouseButton.LeftButton):
            return

        gpos = event.globalPosition()
        if not self._dragging:
            delta = gpos - self._press_global_pos
            if delta.manhattanLength() < self.DRAG_THRESHOLD_PX:
                return
            self._dragging = True
            self._collar_lerp_t = 0.0
            self._drag_start_offset = self._drag_offset
            self._prev_drag_cursor_x = float(gpos.x())
            self.drag_pendulum.reset()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._apply_transition(self.fsm.begin_drag())

        self._pos_x = gpos.x() - self._drag_offset.x()
        self._pos_y = gpos.y() - self._drag_offset.y()
        self.physics.record_drag_sample(time.monotonic(), self._pos_x, self._pos_y)
        self._commit_position()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        was_dragging = self._dragging
        self._mouse_pressed = False
        self._dragging = False
        self._prev_drag_cursor_x = None
        self.unsetCursor()

        if was_dragging:
            bounds = self._current_bounds()
            ground_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
            near_edge = self._detect_near_edge(bounds)

            if (
                near_edge in ("left", "right")
                and "climb" in self.pack.actions
                and not self.fsm.is_in_task_mode
                and self._pos_y < ground_y - 30.0
            ):
                self._apply_transition(self.fsm.begin_climb(on_right_edge=(near_edge == "right"), grabbed=True))
                event.accept()
                return

            should_fall = self.settings.gravity_enabled and self._pos_y < ground_y - 2.0
            if should_fall:
                vx, vy = self.physics.compute_throw_velocity()
                self.physics.start_fall(self._pos_y, vx=vx, vy=vy)
                self._apply_transition(self.fsm.end_drag(will_fall=True), reset_frame=False)
            else:
                if self.settings.gravity_enabled:
                    self._pos_y = ground_y
                    self._pos_x = bounds.clamp_x(self._pos_x, self.width())
                    self._commit_position()
                self._apply_transition(self.fsm.end_drag(will_fall=False))
                self._save_position()
        else:
            prev_action = self.fsm.current_action
            transition = self.fsm.on_poke()
            self._apply_transition(transition, reset_frame=(transition.action != prev_action))

        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._mouse_pressed = False
            self._dragging = False
            self._apply_transition(self.fsm.on_double_click())
            event.accept()

    # ------------------------------------------------------------------
    # Speech Bubble, Task HUD, AGY Live Sync & Pomodoro Handlers
    # ------------------------------------------------------------------
    def say(self, text: str, *, force: bool = False) -> None:
        if not text:
            return
        if not self.settings.show_bubbles and not force:
            return
        if not self.isVisible():
            return
        duration_ms = int(round(self.settings.bubble_duration_sec * 1000))
        self.bubble.show_message(text, duration_ms=duration_ms)
        self.bubble.reposition_above(self._bubble_anchor_rect(), self._current_screen_rect())

    def _refresh_task_hud(self, text: str = "", *, level: int = 0, activity: str = "") -> None:
        if not self.settings.show_task_hud or not self.isVisible() or level <= 0 or not text:
            self.task_hud.hide_hud()
            return
        self.task_hud.set_status(text, level=level, activity=activity)
        self.task_hud.reposition_near(self.frameGeometry(), self._current_screen_rect())
        if self.bubble.isVisible():
            self.bubble.reposition_above(self._bubble_anchor_rect(), self._current_screen_rect())

    def set_active_tasks(self, count: int, label: str = "") -> None:
        """Manually or externally set active parallel task count (0=idle, 1=task_1, 2=task_2, 3+=task_3)."""
        self.physics.stop()
        clean_count = max(0, int(count))
        self.task_bridge.sync_state(clean_count, label)
        transition = self.fsm.set_active_tasks(clean_count, label)
        if transition is not None:
            self._apply_transition(transition)
        if clean_count > 0:
            hud_text = f"⚡ {label}" if label else f"⚡ 并行任务 ×{clean_count}"
            self._refresh_task_hud(hud_text, level=clean_count)
        else:
            self._refresh_task_hud("", level=0)
        self.tray_manager.refresh_tooltip(self.pomodoro.tracker.status_text())

    def _on_external_tasks_updated(self, count: int, label: str) -> None:
        self.set_active_tasks(count, label)

    def _on_agy_snapshot_updated(self, snapshot: AgySnapshot) -> None:
        """React to live Antigravity lifecycle hook updates (PreInvocation / PostToolUse / Stop)."""
        count = snapshot.active_count
        prev_count = self._last_agy_count
        self._last_agy_count = count

        last_ev = snapshot.last_event or {}
        ev_ts = float(last_ev.get("ts") or 0.0)
        is_new_event = ev_ts > self._last_agy_event_ts
        if is_new_event:
            self._last_agy_event_ts = ev_ts

        if count > 0:
            lead = snapshot.active_sessions[0]
            hud_text = snapshot.summary_hud_text()
            self.task_bridge.sync_state(count, f"{lead.workspace} · {lead.activity_label}")

            transition = self.fsm.set_active_tasks(count, "")
            # Suppress default generic task dialogue when we provide a smarter AGY-specific reaction
            if transition is not None:
                custom_line = None
                if prev_count == 0:
                    custom_line = f"⚡ Antigravity 开工啦！[{lead.workspace}] {lead.activity_label}～"
                elif count > prev_count:
                    custom_line = f"⚡ 并行升到 {count} 个任务啦！火力全开～"
                transition.dialogue = custom_line
                self._apply_transition(transition)

            self._refresh_task_hud(hud_text, level=count, activity=lead.activity)

            # High-signal event bubbles (errors or waiting for user reply)
            if is_new_event:
                ev_activity = str(last_ev.get("activity") or "")
                if ev_activity == "oops":
                    self.say("呜哇，刚刚工具执行报错啦！快去瞄一眼～")
                elif ev_activity == "asking":
                    self.say("喂喂，Antigravity 在等你回复问题呢～")
        else:
            self.task_bridge.sync_state(0, "")
            self._refresh_task_hud("", level=0)
            if prev_count > 0:
                transition = self.fsm.set_active_tasks(0, "")
                if transition is not None:
                    if last_ev.get("error"):
                        transition.dialogue = "任务停下来了，好像遇到报错了哦，快去看看日志～"
                        self._apply_transition(transition)
                    else:
                        if int(last_ev.get("tool_count") or 0) >= self.BIG_JOB_TOOLS:
                            steps = int(last_ev.get("tool_count") or 0)
                            ws = str(last_ev.get("workspace") or "Antigravity")
                            celebrate_line = f"大工程搞定啦！[{ws}] 跑了 {steps} 步工具，给你点个大大的赞～"
                            self.tray_manager.notify("✨ Antigravity 任务完成", celebrate_line)
                        else:
                            celebrate_line = transition.dialogue
                        if self.fsm.locked_action is None and "thumbs_up" in self.pack.actions:
                            self._apply_transition(self.fsm.trigger_celebration(dialogue=celebrate_line, duration=4.0))
                        else:
                            self._apply_transition(transition)
                # Refresh quota shortly after an AGY turn finishes (throttled)
                self.usage_poller.refresh_debounced(min_gap_sec=60.0)

        self.tray_manager.refresh_tooltip(self.pomodoro.tracker.status_text())

    def _on_agy_usage_updated(self, snapshot: AgyUsageSnapshot) -> None:
        if self._usage_dialog is not None and self._usage_dialog.isVisible():
            self._usage_dialog.update_snapshot(snapshot)

        if snapshot.is_valid and self.settings.agy_usage_low_threshold > 0:
            threshold = self.settings.agy_usage_low_threshold
            for grp, bucket in snapshot.all_buckets():
                if bucket.percent < threshold:
                    if bucket.id not in self._warned_low_buckets:
                        self._warned_low_buckets.add(bucket.id)
                        reset = bucket.reset_label()
                        reset_note = f"，{reset}" if reset else ""
                        msg = f"注意注意！{grp.short_name} {bucket.short_window_label}只剩 {bucket.percent}% 啦{reset_note}～"
                        self.say(msg, force=True)
                        self.tray_manager.notify("⚠ Antigravity 低额度提醒", msg)
                else:
                    self._warned_low_buckets.discard(bucket.id)

        self.tray_manager.refresh_tooltip(self.pomodoro.tracker.status_text())

    def _on_usage_refresh_state_changed(self, fetching: bool) -> None:
        if self._usage_dialog is not None and self._usage_dialog.isVisible():
            self._usage_dialog.set_refreshing(fetching)

    def open_usage_dialog(self) -> None:
        """Open (or raise) the modeless Antigravity quota usage dialog."""
        if self._usage_dialog is None:
            self._usage_dialog = UsageDialog(
                self.usage_poller.latest_snapshot,
                on_refresh=self.refresh_agy_usage,
                is_fetching=self.usage_poller.is_fetching,
                parent=None,
            )
        else:
            self._usage_dialog.update_snapshot(self.usage_poller.latest_snapshot)
            self._usage_dialog.set_refreshing(self.usage_poller.is_fetching)
        self._usage_dialog.show()
        self._usage_dialog.raise_()
        self._usage_dialog.activateWindow()
        if not self.usage_poller.latest_snapshot.is_valid:
            self.usage_poller.refresh_async()

    def refresh_agy_usage(self) -> None:
        if not self.usage_poller.is_fetching:
            self.usage_poller.refresh_async()

    def toggle_agy_usage_auto(self) -> None:
        self.settings.agy_usage_enabled = not self.settings.agy_usage_enabled
        self.usage_poller.configure(
            enabled=self.settings.agy_usage_enabled,
            interval_minutes=self.settings.agy_usage_interval_min,
        )
        self._save_settings()

    def install_or_uninstall_agy_hook(self) -> None:
        """Toggle konata-pet hook installation inside ~/.gemini/config/hooks.json."""
        try:
            if is_agy_hook_installed():
                uninstall_agy_hook()
                self.say("已安全卸载 konata-pet 的 Antigravity 钩子（不影响 CrossPet 哦）～", force=True)
            else:
                install_agy_hook()
                self.settings.agy_sync_enabled = True
                self.task_bridge.set_agy_sync_enabled(True)
                self._save_settings()
                self.say("已接入 Antigravity Hooks！下次 AGY 干活时我会实时显示进度哦～", force=True)
        except Exception as exc:
            self.say(f"操作 hooks.json 失败：{exc}", force=True)

    def toggle_agy_sync(self) -> None:
        self.settings.agy_sync_enabled = not self.settings.agy_sync_enabled
        self.task_bridge.set_agy_sync_enabled(self.settings.agy_sync_enabled)
        if not self.settings.agy_sync_enabled and self._last_agy_count > 0:
            self._last_agy_count = 0
            self.set_active_tasks(0)
        self._save_settings()

    def toggle_task_hud(self) -> None:
        self.settings.show_task_hud = not self.settings.show_task_hud
        if not self.settings.show_task_hud:
            self.task_hud.hide_hud()
        elif self.fsm.active_tasks > 0:
            snap = self.task_bridge.latest_agy_snapshot
            text = snap.summary_hud_text() if snap.active_count > 0 else f"⚡ 并行任务 ×{self.fsm.active_tasks}"
            act = snap.active_sessions[0].activity if snap.active_sessions else ""
            self._refresh_task_hud(text, level=self.fsm.active_tasks, activity=act)
        self._save_settings()

    def start_pomodoro(self) -> None:
        self.pomodoro.start()

    def stop_pomodoro(self) -> None:
        self.pomodoro.stop()
        self.say("好哒，番茄钟先停掉啦～")

    def _on_pomodoro_work_started(self) -> None:
        line = self.pack.pick_event_dialogue("pomodoro_start") or "番茄钟专注时间开始！加油哦～"
        if not self.fsm.is_in_task_mode and "homework" in self.pack.actions and self.fsm.locked_action is None:
            t = self.fsm.set_manual_action("homework", lock=False)
            t.dialogue = None
            self._apply_transition(t)
        self.say(line, force=True)

    def _on_pomodoro_work_finished(self) -> None:
        line = self.pack.pick_event_dialogue("pomodoro_work_done") or "专注时间结束啦！起来休息一下吧～"
        if not self.fsm.is_in_task_mode and self.fsm.locked_action is None:
            if "thumbs_up" in self.pack.actions:
                self._apply_transition(self.fsm.trigger_celebration(dialogue=None, duration=4.5))
            else:
                celebrate = "eat" if "eat" in self.pack.actions else "idle"
                t = self.fsm.set_manual_action(celebrate, lock=False)
                t.dialogue = None
                self._apply_transition(t)
        self.say(line, force=True)
        self.tray_manager.notify("🍅 番茄钟专注结束", line)

    def _on_pomodoro_break_finished(self) -> None:
        line = self.pack.pick_event_dialogue("pomodoro_break_done") or "休息时间结束啦！准备继续加油吧～"
        self.say(line, force=True)
        self.tray_manager.notify("✨ 休息结束", line)

    def _on_stretch_due(self) -> None:
        line = self.pack.pick_event_dialogue("stretch_reminder") or "坐了好久啦，起来伸个懒腰喝口水吧！"
        self.say(line, force=True)
        self.tray_manager.notify("💧 久坐提醒", line)

    # ------------------------------------------------------------------
    # Menu & Settings Actions
    # ------------------------------------------------------------------
    def trigger_manual_action(self, action_name: str) -> None:
        self.physics.stop()
        transition = self.fsm.set_manual_action(
            action_name,
            lock=False,
            prefer_right_edge=self._prefer_right_edge(),
        )
        self.task_bridge.sync_state(self.fsm.active_tasks, self.fsm.active_task_label)
        if self.fsm.active_tasks == 0:
            self._refresh_task_hud("", level=0)
        self._apply_transition(transition)
        self.tray_manager.refresh_tooltip(self.pomodoro.tracker.status_text())

    def toggle_lock_action(self) -> None:
        locked = self.fsm.toggle_lock_current()
        if locked:
            self.say(f"已锁定「{self.fsm.current_spec.label}」，随时可以在右键菜单解除哦～")
        else:
            self.say("解除锁定啦，我可以自由活动咯～")

    def set_scale(self, scale: float) -> None:
        self.settings.scale = scale
        self.settings.clamp()
        snap = None
        if self.fsm.is_climbing or self.fsm.is_edge_peeking:
            snap = "right" if self.fsm.facing_right else "left"
        self._sync_window_size(anchor_feet=True, snap_edge=snap)
        self._sync_animation(reset_frame=False)
        self._save_settings()

    def toggle_auto_behavior(self) -> None:
        self.settings.auto_behavior = not self.settings.auto_behavior
        self.fsm.auto_behavior = self.settings.auto_behavior
        self._save_settings()

    def toggle_gravity(self) -> None:
        self.settings.gravity_enabled = not self.settings.gravity_enabled
        if self.settings.gravity_enabled and not self.fsm.is_climbing:
            self.snap_to_taskbar()
        self._save_settings()

    def toggle_always_on_top(self) -> None:
        self.settings.always_on_top = not self.settings.always_on_top
        self._apply_window_flags(show_again=self.isVisible())
        self._save_settings()

    def toggle_bubbles(self) -> None:
        self.settings.show_bubbles = not self.settings.show_bubbles
        if not self.settings.show_bubbles:
            self.bubble.hide_immediately()
        self._save_settings()

    def toggle_stretch_reminder(self) -> None:
        self.settings.stretch_reminder_enabled = not self.settings.stretch_reminder_enabled
        self.pomodoro.configure(
            work_minutes=self.settings.pomodoro_work_min,
            break_minutes=self.settings.pomodoro_break_min,
            stretch_enabled=self.settings.stretch_reminder_enabled,
            stretch_minutes=self.settings.stretch_reminder_min,
        )
        self._save_settings()
        if self.settings.stretch_reminder_enabled:
            self.say(f"开启久坐提醒啦！每 {self.settings.stretch_reminder_min} 分钟提醒你活动一下～")

    def snap_to_taskbar(self) -> None:
        self.physics.stop()
        if self.fsm.is_climbing:
            self._apply_transition(self.fsm.set_manual_action("idle", lock=False))
        bounds = self._current_bounds()
        self._pos_x = bounds.clamp_x(self._pos_x, self.width())
        self._pos_y = float(bounds.ground_window_y(self.height(), self.current_baseline_ratio))
        self._commit_position()
        self._save_position()

    def switch_character(self, pack_id: str) -> None:
        if pack_id not in self.packs or pack_id == self.pack.id:
            return
        self.pack = self.packs[pack_id]
        self.settings.character_id = pack_id
        self.sprite_cache = SpriteFrameCache(self.pack)
        self.setWindowTitle(f"Konata Desktop Pet — {self.pack.name}")
        self._apply_transition(self.fsm.set_pack(self.pack))
        self.tray_manager.refresh_icon()
        self.tray_manager.refresh_tooltip(self.pomodoro.tracker.status_text())
        self._save_settings()

    def reload_character_packs(self) -> None:
        self.packs = discover_character_packs([builtin_characters_dir(), user_characters_dir()])
        if self.pack.id in self.packs:
            self.pack = self.packs[self.pack.id]
            self.sprite_cache = SpriteFrameCache(self.pack)
            self.fsm.pack = self.pack
            self._sync_window_size(anchor_feet=True)
            self._sync_animation(reset_frame=False)
        self.say(f"重新扫描完成！当前共有 {len(self.packs)} 个角色包，{len(self.pack.actions)} 个动作～")

    def open_user_characters_dir(self) -> None:
        target = user_characters_dir()
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(
            self.settings,
            self.packs,
            on_open_characters_dir=self.open_user_characters_dir,
            on_toggle_agy_hook=self.install_or_uninstall_agy_hook,
            parent=self,
        )
        if dialog.exec():
            new_settings = dialog.build_settings()
            self._apply_new_settings(new_settings)

    def _apply_new_settings(self, new_settings: PetSettings) -> None:
        old_char = self.settings.character_id
        old_top = self.settings.always_on_top
        old_scale = self.settings.scale

        self.settings = new_settings
        self.fsm.auto_behavior = new_settings.auto_behavior
        self.pomodoro.configure(
            work_minutes=new_settings.pomodoro_work_min,
            break_minutes=new_settings.pomodoro_break_min,
            stretch_enabled=new_settings.stretch_reminder_enabled,
            stretch_minutes=new_settings.stretch_reminder_min,
        )
        self.task_bridge.reconfigure(
            agy_sync_enabled=new_settings.agy_sync_enabled,
            http_enabled=new_settings.task_api_enabled,
            http_port=new_settings.task_api_port,
        )
        self.usage_poller.configure(
            enabled=new_settings.agy_usage_enabled,
            interval_minutes=new_settings.agy_usage_interval_min,
        )

        if not new_settings.show_bubbles:
            self.bubble.hide_immediately()
        if not new_settings.show_task_hud:
            self.task_hud.hide_hud()
        if new_settings.character_id != old_char and new_settings.character_id in self.packs:
            self.switch_character(new_settings.character_id)
        if abs(new_settings.scale - old_scale) > 1e-3:
            self._sync_window_size(anchor_feet=True)
            self._sync_animation(reset_frame=False)
        if new_settings.always_on_top != old_top:
            self._apply_window_flags(show_again=self.isVisible())
        if new_settings.gravity_enabled and not self.fsm.is_climbing:
            self.snap_to_taskbar()

        self._save_settings()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.bubble.hide_immediately()
            self.task_hud.hide_hud()
            self.hide()
        else:
            self.show()
            self.raise_()
            if self.fsm.active_tasks > 0 and self.settings.show_task_hud:
                snap = self.task_bridge.latest_agy_snapshot
                text = snap.summary_hud_text() if snap.active_count > 0 else f"⚡ 并行任务 ×{self.fsm.active_tasks}"
                act = snap.active_sessions[0].activity if snap.active_sessions else ""
                self._refresh_task_hud(text, level=self.fsm.active_tasks, activity=act)

    def _save_position(self) -> None:
        self.settings.last_x = int(round(self._pos_x))
        self.settings.last_y = int(round(self._pos_y))
        self._save_settings()

    def _save_settings(self) -> None:
        self.settings.save(self.config_path)

    def quit_application(self) -> None:
        self._save_position()
        self.task_bridge.stop_http_server()
        self.bubble.hide_immediately()
        self.task_hud.hide_hud()
        if self._usage_dialog is not None:
            self._usage_dialog.close()
        self.tray_manager.tray.hide()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_position()
        self.task_bridge.stop_http_server()
        self.bubble.hide_immediately()
        self.task_hud.hide_hud()
        super().closeEvent(event)
