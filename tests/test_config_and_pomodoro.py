"""Tests for PetSettings persistence and PomodoroTracker."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.config import PetSettings
from konata_pet.pomodoro import PomodoroPhase, PomodoroTracker


class TestConfigAndPomodoro(unittest.TestCase):
    def test_settings_save_load_and_clamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            s = PetSettings(scale=9.9, pomodoro_work_min=0, always_on_top=False)
            s.save(cfg_path)

            loaded = PetSettings.load(cfg_path)
            self.assertEqual(loaded.scale, 2.0)
            self.assertEqual(loaded.pomodoro_work_min, 1)
            self.assertFalse(loaded.always_on_top)

    def test_pomodoro_work_to_break_cycle(self) -> None:
        tracker = PomodoroTracker(work_minutes=1, break_minutes=1, stretch_enabled=True, stretch_minutes=1)
        tracker.start_work()
        self.assertEqual(tracker.phase, PomodoroPhase.WORK)
        self.assertEqual(tracker.remaining_seconds, 60)

        work_done = False
        stretch_fired = False
        for _ in range(60):
            ev = tracker.tick_one_second()
            work_done = work_done or ev.work_finished
            stretch_fired = stretch_fired or ev.stretch_due

        self.assertTrue(work_done)
        self.assertTrue(stretch_fired)
        self.assertEqual(tracker.completed_cycles, 1)
        self.assertEqual(tracker.phase, PomodoroPhase.BREAK)

        break_done = False
        for _ in range(60):
            ev = tracker.tick_one_second()
            break_done = break_done or ev.break_finished

        self.assertTrue(break_done)
        self.assertEqual(tracker.phase, PomodoroPhase.IDLE)


if __name__ == "__main__":
    unittest.main()
