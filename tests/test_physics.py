"""Tests for desktop pet 2D gravity and throw physics."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.physics import PetPhysics, ScreenBounds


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


if __name__ == "__main__":
    unittest.main()
