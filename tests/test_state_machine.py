"""Tests for BehaviorStateMachine including pet, climb, edge_peek, and task modes."""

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

    def test_poke_triggers_pet_reaction_and_recovers(self) -> None:
        self.fsm.set_manual_action("idle", lock=False)
        transition = self.fsm.on_poke()
        self.assertEqual(transition.action, "pet")
        self.assertIsNotNone(transition.dialogue)

        # After temporary reaction expires, returns to idle
        self.fsm.remaining_sec = 0.1
        back = self.fsm.tick(0.2)
        self.assertIsNotNone(back)
        self.assertEqual(back.action, "idle")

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

    def test_climb_and_edge_peek_snap_to_edges(self) -> None:
        t_climb = self.fsm.begin_climb(on_right_edge=False, grabbed=True)
        self.assertEqual(t_climb.action, "climb")
        self.assertFalse(t_climb.facing_right)
        self.assertEqual(t_climb.snap_edge, "left")
        self.assertTrue(self.fsm.is_climbing)

        t_peek = self.fsm.begin_edge_peek(on_right_edge=True)
        self.assertEqual(t_peek.action, "edge_peek")
        self.assertTrue(t_peek.facing_right)
        self.assertEqual(t_peek.snap_edge, "right")
        self.assertTrue(self.fsm.is_edge_peeking)

    def test_active_tasks_workload_transitions(self) -> None:
        t1 = self.fsm.set_active_tasks(1)
        self.assertIsNotNone(t1)
        self.assertEqual(t1.action, "task_1")

        # Autonomous tick does not interrupt active task mode
        self.fsm.remaining_sec = 0.01
        self.assertIsNone(self.fsm.tick(10.0))
        self.assertEqual(self.fsm.current_action, "task_1")

        # Poking during task mode keeps task_1 and returns dialogue
        t_poke = self.fsm.on_poke()
        self.assertEqual(t_poke.action, "task_1")
        self.assertIsNotNone(t_poke.dialogue)

        t2 = self.fsm.set_active_tasks(2, label="跑单测")
        self.assertIsNotNone(t2)
        self.assertEqual(t2.action, "task_2")
        self.assertIn("跑单测", t2.dialogue or "")

        t3 = self.fsm.set_active_tasks(4)
        self.assertIsNotNone(t3)
        self.assertEqual(t3.action, "task_3")

        # Dragging and landing while tasks are active returns right back to task_3
        self.fsm.begin_drag()
        self.fsm.end_drag(will_fall=True)
        t_land = self.fsm.on_landed(fall_distance=50.0)
        self.assertEqual(t_land.action, "task_3")

        # Clearing tasks returns to idle with celebratory dialogue
        t0 = self.fsm.set_active_tasks(0)
        self.assertIsNotNone(t0)
        self.assertEqual(t0.action, "idle")
        self.assertIsNotNone(t0.dialogue)

    def test_celebration_thumbs_up_and_recovery(self) -> None:
        t = self.fsm.trigger_celebration(dialogue="干得漂亮！", duration=2.0)
        self.assertEqual(t.action, "thumbs_up")
        self.assertEqual(t.dialogue, "干得漂亮！")

        self.fsm.remaining_sec = 0.1
        back = self.fsm.tick(0.2)
        self.assertIsNotNone(back)
        self.assertEqual(back.action, "idle")

    def test_double_click_cycles_actions(self) -> None:
        seen = set()
        for _ in range(8):
            t = self.fsm.on_double_click()
            seen.add(t.action)
        self.assertEqual(seen, {"eat", "gaming", "read_manga", "homework", "thumbs_up", "walk", "edge_peek", "idle"})


if __name__ == "__main__":
    unittest.main()
