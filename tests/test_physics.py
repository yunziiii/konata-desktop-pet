"""Tests for desktop pet 2D gravity and throw physics."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.physics import DragPendulum, PetPhysics, ScreenBounds


class TestPetPhysics(unittest.TestCase):
    def test_ground_alignment_with_baseline(self) -> None:
        bounds = ScreenBounds(left=0, top=0, right=1920, bottom=1040)
        # Window height 220, baseline 0.953125 -> baseline px = 210
        y = bounds.ground_window_y(220, 0.953125)
        self.assertEqual(y, 1040 - 210 + 1)

    def test_gravity_lands_on_taskbar(self) -> None:
        bounds = ScreenBounds(left=0, top=0, right=1920, bottom=1040)
        physics = PetPhysics(gravity=2000.0)
        x, y = 500.0, 200.0
        physics.start_fall(y)

        landed = False
        fall_distance = 0.0
        for _ in range(200):
            res = physics.step(x, y, 0.016, 220, 220, 0.953125, bounds)
            x, y = res.x, res.y
            if res.landed:
                landed = True
                fall_distance = res.fall_distance
                break

        self.assertTrue(landed)
        self.assertFalse(physics.is_falling)
        self.assertEqual(y, float(bounds.ground_window_y(220, 0.953125)))
        self.assertGreater(fall_distance, 500.0)

    def test_throw_velocity_and_wall_bounce(self) -> None:
        bounds = ScreenBounds(left=0, top=0, right=800, bottom=600)
        physics = PetPhysics()
        physics.record_drag_sample(1.00, 100.0, 200.0)
        physics.record_drag_sample(1.05, 200.0, 180.0)
        vx, vy = physics.compute_throw_velocity()
        self.assertGreater(vx, 0.0)
        self.assertLess(vy, 0.0)

        # Throw hard into right wall
        physics.start_fall(100.0, vx=1000.0, vy=0.0)
        res = physics.step(575.0, 100.0, 0.03, 220, 220, 0.95, bounds)
        self.assertTrue(res.hit_wall)
        self.assertEqual(res.x, 580.0)
        self.assertLess(physics.vx, 0.0)

    def test_directional_drag_pendulum_maps_left_and_right_frames(self) -> None:
        swing_frames = (2, 1, 0, 5, 6)
        pendulum = DragPendulum()

        # Dragging right (vx > 0) swings legs left -> negative angle -> drag_03 (index 2)
        for _ in range(25):
            pendulum.step(drag_vx=900.0, dt=0.016)
        self.assertLess(pendulum.angle, -0.5)
        self.assertEqual(pendulum.select_frame(swing_frames), 2)

        # Dragging left (vx < 0) swings legs right -> positive angle -> drag_07 (index 6)
        for _ in range(40):
            pendulum.step(drag_vx=-900.0, dt=0.016)
        self.assertGreater(pendulum.angle, 0.5)
        self.assertEqual(pendulum.select_frame(swing_frames), 6)

        # Holding still settles smoothly back to neutral center -> drag_01 (index 0)
        for _ in range(120):
            pendulum.step(drag_vx=0.0, dt=0.016)
        self.assertAlmostEqual(pendulum.angle, 0.0, places=1)
        self.assertEqual(pendulum.select_frame(swing_frames), 0)


if __name__ == "__main__":
    unittest.main()
