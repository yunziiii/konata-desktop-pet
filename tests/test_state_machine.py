"""Tests for BehaviorStateMachine."""

from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.character_pack import builtin_characters_dir, discover_character_packs
from konata_pet.state_machine import BehaviorStateMachine


class TestBehaviorStateMachine(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = discover_character_packs([builtin_characters_dir()])["konata_winter"]
        self.fsm = BehaviorStateMachine(self.pack, auto_behavior=True, rng=random.Random(42))

    def test_autonomous_tick_transitions(self) -> None:
        self.fsm.remaining_sec = 0.5
        self.assertIsNone(self.fsm.tick(0.2))
        transition = self.fsm.tick(0.4)
        self.assertIsNotNone(transition)
        self.assertIn(transition.action, self.pack.actions)
        self.assertNotEqual(transition.action, "drag")

    def test_locked_action_prevents_autonomous_switch(self) -> None:
        self.fsm.set_manual_action("gaming", lock=True)
        self.fsm.remaining_sec = 0.1
        self.assertIsNone(self.fsm.tick(5.0))
        self.assertEqual(self.fsm.current_action, "gaming")

    def test_poke_wakes_sleeping_pet(self) -> None:
        self.fsm.set_manual_action("sleep", lock=False)
        transition = self.fsm.on_poke()
        self.assertEqual(transition.action, "idle")
        self.assertIsNotNone(transition.dialogue)

    def test_drag_and_land_high_dialogue(self) -> None:
        t_drag = self.fsm.begin_drag()
        self.assertEqual(t_drag.action, "drag")
        self.assertTrue(self.fsm.is_dragging)

        t_fall = self.fsm.end_drag(will_fall=True)
        self.assertTrue(self.fsm.is_falling)
        self.assertEqual(t_fall.action, "drag")

        t_land = self.fsm.on_landed(fall_distance=260.0)
        self.assertFalse(self.fsm.is_falling)
        self.assertEqual(t_land.action, "idle")
        self.assertIsNotNone(t_land.dialogue)

    def test_double_click_cycles_actions(self) -> None:
        seen = set()
        for _ in range(4):
            t = self.fsm.on_double_click()
            seen.add(t.action)
        self.assertEqual(seen, {"eat", "gaming", "walk", "idle"})


if __name__ == "__main__":
    unittest.main()
