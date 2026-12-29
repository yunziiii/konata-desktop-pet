"""Tests for CharacterPack discovery, manifest parsing, and task/edge metadata."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.character_pack import CharacterPack, builtin_characters_dir, discover_character_packs


class TestCharacterPack(unittest.TestCase):
    def test_builtin_konata_pack_loads_all_fifteen_actions(self) -> None:
        packs = discover_character_packs([builtin_characters_dir()])
        self.assertIn("konata_winter", packs)

        konata = packs["konata_winter"]
        self.assertEqual(konata.name, "泉此方（冬装）")

        expected_counts = {
            "idle": 8,
            "walk": 8,
            "drag": 8,
            "gaming": 8,
            "sleep": 8,
            "eat": 8,
            "read_manga": 8,
            "homework": 8,
            "thumbs_up": 8,
            "pet": 8,
            "climb": 8,
            "edge_peek": 8,
            "task_1": 8,
            "task_2": 8,
            "task_3": 12,
        }
        for action, count in expected_counts.items():
            self.assertIn(action, konata.actions)
            frames = konata.resolve_frame_paths(action)
            self.assertEqual(len(frames), count, f"Expected {count} frames for {action}")

        self.assertNotIn("drag", [a.name for a in konata.autonomous_actions()])
        self.assertTrue(konata.actions["walk"].movable)
        self.assertEqual(konata.actions["drag"].anchor, "collar")
        self.assertEqual(konata.actions["climb"].edge_mode, "climb")
        self.assertEqual(konata.actions["edge_peek"].edge_mode, "peek")

        # Task level mapping (0 -> None, 1 -> task_1, 2 -> task_2, 3/5 -> task_3)
        self.assertIsNone(konata.action_for_task_count(0))
        self.assertEqual(konata.action_for_task_count(1), "task_1")
        self.assertEqual(konata.action_for_task_count(2), "task_2")
        self.assertEqual(konata.action_for_task_count(3), "task_3")
        self.assertEqual(konata.action_for_task_count(7), "task_3")
        self.assertAlmostEqual(konata.baseline_for("task_3"), 0.9609375)
        # Calibrated per-action scales keep standing idle larger than zoomed sitting sprites
        self.assertEqual(konata.default_size, 290)
        self.assertGreater(konata.scale_for("idle"), konata.scale_for("eat"))
        self.assertEqual(konata.actions["drag"].swing_frames, (2, 1, 0, 5, 6))

    def test_auto_discovers_extra_frames_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pack_dir = Path(tmp) / "custom_pet"
            (pack_dir / "frames" / "idle").mkdir(parents=True)
            (pack_dir / "frames" / "dance").mkdir(parents=True)

            png_bytes = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
                b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            (pack_dir / "frames" / "idle" / "01.png").write_bytes(png_bytes)
            (pack_dir / "frames" / "dance" / "01.png").write_bytes(png_bytes)

            manifest = {
                "id": "custom_pet",
                "name": "Test Pet",
                "actions": {
                    "idle": {"label": "Idle", "frames_dir": "frames/idle", "fps": 5},
                },
            }
            (pack_dir / "character.json").write_text(json.dumps(manifest), encoding="utf-8")

            pack = CharacterPack.from_directory(pack_dir)
            self.assertIn("idle", pack.actions)
            self.assertIn("dance", pack.actions)
            self.assertEqual(len(pack.resolve_frame_paths("dance")), 1)


if __name__ == "__main__":
    unittest.main()
