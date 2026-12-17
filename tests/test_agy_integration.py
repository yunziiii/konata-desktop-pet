"""Tests for Antigravity lifecycle hooks, session tracking, and hooks.json merging."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from konata_pet.agy_hook import apply_event_to_state, classify_tool
from konata_pet.agy_integration import (
    HOOK_KEY,
    agy_hook_script_path,
    install_agy_hook,
    is_agy_hook_installed,
    read_agy_snapshot,
    uninstall_agy_hook,
)


class TestAgyIntegration(unittest.TestCase):
    def test_tool_classification(self) -> None:
        self.assertEqual(classify_tool("read_file"), "reading")
        self.assertEqual(classify_tool("edit_file"), "writing")
        self.assertEqual(classify_tool("run_command"), "running")
        self.assertEqual(classify_tool("search_web"), "searching")
        self.assertEqual(classify_tool("invoke_subagent"), "delegating")
        self.assertEqual(classify_tool("ask_question"), "asking")
        self.assertEqual(classify_tool("run_command", has_error=True), "oops")
        self.assertIsNone(classify_tool("update_focus"))

    def test_parallel_conversations_lifecycle_and_pruning(self) -> None:
        book: dict = {}
        t0 = 1000.0

        # Conversation 1 starts
        book = apply_event_to_state(
            book,
            "PreInvocation",
            {"conversationId": "conv-1", "invocationNum": 0, "workspacePaths": ["C:/work/desktoppet"]},
            now=t0,
        )
        # Conversation 1 edits a file
        book = apply_event_to_state(
            book,
            "PostToolUse",
            {"conversationId": "conv-1", "toolCall": {"name": "edit_file"}, "cwd": "C:/work/desktoppet"},
            now=t0 + 2,
        )
        # Conversation 2 starts in parallel
        book = apply_event_to_state(
            book,
            "PreInvocation",
            {"conversationId": "conv-2", "invocationNum": 0, "workspacePaths": ["C:/work/api-server"]},
            now=t0 + 4,
        )
        # Conversation 3 starts in parallel
        book = apply_event_to_state(
            book,
            "PreInvocation",
            {"conversationId": "conv-3", "invocationNum": 0, "workspacePaths": ["C:/work/web-ui"]},
            now=t0 + 6,
        )

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "agy_sessions.json"
            state_path.write_text(json.dumps(book), encoding="utf-8")
            snap = read_agy_snapshot(state_path, now=t0 + 8)
            self.assertEqual(snap.active_count, 3)
            self.assertIn("×3", snap.summary_hud_text(now=t0 + 8))

            # Stop with fullyIdle=False keeps conv-2 active (background tasks still running)
            book = apply_event_to_state(
                book,
                "Stop",
                {"conversationId": "conv-2", "fullyIdle": False, "terminationReason": "NO_TOOL_CALL"},
                now=t0 + 10,
            )
            # Stop with fullyIdle=True finishes conv-1
            book = apply_event_to_state(
                book,
                "Stop",
                {"conversationId": "conv-1", "fullyIdle": True, "terminationReason": "NO_TOOL_CALL"},
                now=t0 + 12,
            )
            state_path.write_text(json.dumps(book), encoding="utf-8")
            snap2 = read_agy_snapshot(state_path, now=t0 + 13)
            self.assertEqual(snap2.active_count, 2)

            # Stale timeout prunes long-silent sessions automatically
            snap_stale = read_agy_snapshot(state_path, now=t0 + 1200)
            self.assertEqual(snap_stale.active_count, 0)

    def test_hook_script_subprocess_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "agy_sessions.json"
            env = dict(os.environ)
            env["KONATA_PET_AGY_STATE"] = str(state_path)

            payload = json.dumps(
                {
                    "conversationId": "conv-subproc",
                    "invocationNum": 0,
                    "workspacePaths": ["C:/Users/demo/desktoppet"],
                    "hookEventName": "PreInvocation",
                }
            )
            proc = subprocess.run(
                [sys.executable, str(agy_hook_script_path()), "PreInvocation"],
                input=payload,
                text=True,
                capture_output=True,
                env=env,
                timeout=10,
                check=False,
            )
            self.assertEqual(proc.returncode, 0)
            # Antigravity requires valid JSON on stdout
            self.assertEqual(json.loads(proc.stdout.strip()), {})

            snap = read_agy_snapshot(state_path)
            self.assertEqual(snap.active_count, 1)
            self.assertEqual(snap.active_sessions[0].workspace, "desktoppet")
            self.assertEqual(snap.active_sessions[0].activity, "thinking")

    def test_install_and_uninstall_preserves_existing_crosspet_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hooks_path = Path(tmp) / "hooks.json"
            existing = {
                "crosspet": {
                    "PreInvocation": [{"type": "command", "command": "python crosspet-hook.py gemini PreInvocation"}]
                }
            }
            hooks_path.write_text(json.dumps(existing), encoding="utf-8")

            self.assertFalse(is_agy_hook_installed(hooks_path))
            out_path, backup_path = install_agy_hook(hooks_path)
            self.assertEqual(out_path, hooks_path)
            self.assertIsNotNone(backup_path)
            self.assertTrue(backup_path.is_file())
            self.assertTrue(is_agy_hook_installed(hooks_path))

            merged = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertIn("crosspet", merged)
            self.assertIn(HOOK_KEY, merged)
            self.assertIn("PreInvocation", merged[HOOK_KEY])
            self.assertIn("PostToolUse", merged[HOOK_KEY])
            self.assertIn("Stop", merged[HOOK_KEY])

            # Uninstall removes only konata-pet and keeps crosspet intact
            self.assertTrue(uninstall_agy_hook(hooks_path))
            self.assertFalse(is_agy_hook_installed(hooks_path))
            after = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertIn("crosspet", after)
            self.assertNotIn(HOOK_KEY, after)


if __name__ == "__main__":
    unittest.main()
