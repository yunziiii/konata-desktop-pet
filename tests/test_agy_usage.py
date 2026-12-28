"""Tests for Antigravity (`agy usage --json`) quota parsing, countdown formatting, and cache."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.agy_usage import (
    format_reset_countdown,
    load_cached_usage,
    parse_agy_usage_json,
    save_cached_usage,
)

SAMPLE_AGY_JSON = json.dumps(
    {
        "conversation_id": "",
        "status": "SUCCESS",
        "response": "Gemini Models\tWeekly Limit Remaining\t82%\t2026-12-29T06:54:43Z\n",
        "command": {
            "name": "usage",
            "data": {
                "description": "Within each group, models share a weekly limit and a 5-hour limit.",
                "groups": [
                    {
                        "name": "Gemini Models",
                        "description": "Models within this group: Gemini Neon, Gemini Carbon",
                        "buckets": [
                            {
                                "id": "gemini-weekly",
                                "name": "Weekly Limit Remaining",
                                "window": "weekly",
                                "remaining_fraction": 0.8244,
                                "reset_time": "2026-12-29T06:54:43Z",
                            },
                            {
                                "id": "gemini-5h",
                                "name": "Five Hour Limit Remaining",
                                "window": "5h",
                                "remaining_fraction": 0.172,
                                "reset_time": "2026-12-28T16:28:39Z",
                            },
                        ],
                    },
                    {
                        "name": "Claude and GPT models",
                        "description": "Models within this group: Claude Opus, Claude Sonnet",
                        "buckets": [
                            {
                                "id": "3p-weekly",
                                "name": "Weekly Limit Remaining",
                                "window": "weekly",
                                "remaining_fraction": 1.0,
                            },
                            {
                                "id": "3p-5h",
                                "name": "Five Hour Limit Remaining",
                                "window": "5h",
                                "remaining_fraction": 1.0,
                            },
                        ],
                    },
                ],
            },
        },
    }
)


class TestAgyUsage(unittest.TestCase):
    def test_parse_real_agy_usage_json_and_sort_order(self) -> None:
        snap = parse_agy_usage_json(SAMPLE_AGY_JSON, fetched_at=1700000000.0)
        self.assertTrue(snap.is_valid)
        self.assertEqual(len(snap.groups), 2)

        gemini = snap.groups[0]
        self.assertEqual(gemini.short_name, "Gemini")
        # 5h bucket should be sorted before weekly bucket
        self.assertEqual(gemini.buckets[0].window, "5h")
        self.assertEqual(gemini.buckets[0].percent, 17)
        self.assertEqual(gemini.buckets[1].window, "weekly")
        self.assertEqual(gemini.buckets[1].percent, 82)

        compact = snap.compact_summary()
        self.assertIn("Gemini: 5h 17% / 周 82%", compact)
        self.assertIn("Claude/GPT: 5h 100% / 周 100%", compact)

        now_utc = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
        lines = snap.menu_lines(now_utc=now_utc)
        self.assertTrue(lines[0].startswith("🔴 Gemini 5小时额度：17%"))
        self.assertIn("4小时28分后重置", lines[0])

    def test_reset_countdown_formatting(self) -> None:
        now_utc = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(format_reset_countdown("2026-12-28T16:28:39Z", now_utc=now_utc), "4小时28分后重置")
        self.assertEqual(format_reset_countdown("2026-12-30T14:00:00Z", now_utc=now_utc), "2天2小时后重置")
        self.assertEqual(format_reset_countdown("2026-12-28T11:59:00Z", now_utc=now_utc), "即将重置")
        self.assertEqual(format_reset_countdown("", now_utc=now_utc), "")

    def test_cache_roundtrip_and_error_handling(self) -> None:
        snap = parse_agy_usage_json(SAMPLE_AGY_JSON, fetched_at=1700000000.0)
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "agy_usage_cache.json"
            save_cached_usage(snap, cache_path)
            loaded = load_cached_usage(cache_path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.compact_summary(), snap.compact_summary())

        err_snap = parse_agy_usage_json('{"status":"ERROR","error":"not signed in"}')
        self.assertFalse(err_snap.is_valid)
        self.assertIn("not signed in", err_snap.error)


if __name__ == "__main__":
    unittest.main()
