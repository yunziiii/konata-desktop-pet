"""Lightweight 2D desktop physics for dragging, throwing, and gravity landing."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class ScreenBounds:
    """Usable screen rectangle (excluding taskbar)."""

    left: int
    top: int
    right: int
    bottom: int

    def ground_window_y(self, window_height: int, baseline_ratio: float) -> int:
        """Compute window top Y so the character's feet rest directly on the taskbar."""
        baseline_px = int(round(window_height * baseline_ratio))
        return self.bottom - baseline_px + 1

    def clamp_x(self, x: float, window_width: int) -> float:
        min_x = float(self.left)
        max_x = float(max(self.left, self.right - window_width))
        return max(min_x, min(max_x, x))


@dataclass
class PhysicsStepResult:
    """Outcome of a single physics tick."""

    x: float
    y: float
    landed: bool = False
    fall_distance: float = 0.0
    hit_wall: bool = False


class PetPhysics:
    """Handles drag velocity sampling, gravity fall, and gentle wall bounce."""

    def __init__(
        self,
        gravity: float = 1950.0,
        air_drag: float = 0.985,
        wall_bounce: float = 0.45,
        max_throw_speed: float = 1100.0,
    ) -> None:
        self.gravity = gravity
        self.air_drag = air_drag
        self.wall_bounce = wall_bounce
        self.max_throw_speed = max_throw_speed

        self.vx: float = 0.0
        self.vy: float = 0.0
        self._falling: bool = False
        self._fall_start_y: float = 0.0
        self._drag_samples: deque[tuple[float, float, float]] = deque(maxlen=6)

    @property
    def is_falling(self) -> bool:
        return self._falling

    def reset_drag(self) -> None:
        self._drag_samples.clear()
        self.vx = 0.0
        self.vy = 0.0
        self._falling = False

    def record_drag_sample(self, timestamp_sec: float, x: float, y: float) -> None:
        """Record a cursor/window sample while dragging to estimate release velocity."""
        self._drag_samples.append((timestamp_sec, x, y))

    def compute_throw_velocity(self) -> tuple[float, float]:
        """Estimate release velocity (px/s) from recent drag samples."""
        if len(self._drag_samples) < 2:
            return (0.0, 0.0)
        t0, x0, y0 = self._drag_samples[0]
        t1, x1, y1 = self._drag_samples[-1]
        dt = t1 - t0
        if dt <= 1e-4 or dt > 0.35:
            return (0.0, 0.0)

        vx = (x1 - x0) / dt * 0.55
        vy = (y1 - y0) / dt * 0.45
        vx = max(-self.max_throw_speed, min(self.max_throw_speed, vx))
        vy = max(-self.max_throw_speed, min(self.max_throw_speed, vy))
        return (vx, vy)

    def start_fall(self, current_y: float, vx: float = 0.0, vy: float = 0.0) -> None:
        """Begin gravity simulation from the given height and initial velocity."""
        self.vx = vx
        self.vy = vy
        self._fall_start_y = current_y
        self._falling = True

    def stop(self) -> None:
        self.vx = 0.0
        self.vy = 0.0
        self._falling = False

    def step(
        self,
        x: float,
        y: float,
        dt: float,
        window_width: int,
        window_height: int,
        baseline_ratio: float,
        bounds: ScreenBounds,
    ) -> PhysicsStepResult:
        """Advance physics by dt seconds."""
        if not self._falling:
            return PhysicsStepResult(x=x, y=y)

        safe_dt = max(0.001, min(0.05, dt))
        self.vy += self.gravity * safe_dt
        self.vx *= self.air_drag

        next_x = x + self.vx * safe_dt
        next_y = y + self.vy * safe_dt

        hit_wall = False
        min_x = float(bounds.left)
        max_x = float(max(bounds.left, bounds.right - window_width))
        if next_x < min_x:
            next_x = min_x
            self.vx = abs(self.vx) * self.wall_bounce
            hit_wall = True
        elif next_x > max_x:
            next_x = max_x
            self.vx = -abs(self.vx) * self.wall_bounce
            hit_wall = True

        # Keep head from flying above screen top
        min_y = float(bounds.top - int(window_height * 0.15))
        if next_y < min_y:
            next_y = min_y
            self.vy = max(0.0, -self.vy * 0.25)

        ground_y = float(bounds.ground_window_y(window_height, baseline_ratio))
        if next_y >= ground_y:
            fall_distance = max(0.0, ground_y - self._fall_start_y)
            self.stop()
            return PhysicsStepResult(
                x=next_x,
                y=ground_y,
                landed=True,
                fall_distance=fall_distance,
                hit_wall=hit_wall,
            )

        return PhysicsStepResult(x=next_x, y=next_y, landed=False, hit_wall=hit_wall)
