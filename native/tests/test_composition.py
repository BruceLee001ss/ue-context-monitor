"""Composition-estimate regression tests."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))

import ue_context_monitor as core  # noqa: E402


def _message(role: str, text: str) -> dict:
    return {
        "type": "response_item",
        "payload": {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]},
    }


class CompositionTests(unittest.TestCase):
    def test_compaction_resets_temporary_instructions_and_world_state_is_metadata(self):
        base = "B" * 100
        records = [
            {"type": "session_meta", "payload": {"id": "test-session", "base_instructions": base}},
            _message("developer", "D" * 20),
            {
                "type": "world_state",
                "payload": {
                    "full": True,
                    "state": {
                        "host_skills": {"entry": "H" * 5000},
                        "permissions": {"approved_command_prefixes": ["P" * 5000]},
                    },
                },
            },
            _message("user", "U" * 10),
            {"type": "compacted", "payload": {"message": "S" * 7}},
            _message("developer", "E" * 5),
            {
                "type": "world_state",
                "payload": {"full": True, "state": {"host_skills": {"entry": "H" * 5000}}},
            },
            _message("user", "Q" * 3),
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "session.jsonl"
            path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")
            tracker = core.SessionTracker(path)
            tracker.refresh()
            comp = tracker.composition_snapshot()

        self.assertIsNotNone(comp)
        groups = {group["id"]: group for group in comp["groups"]}
        self.assertEqual(groups["instructions"]["chars"], len(base) + 5)
        self.assertEqual(comp["instructionBreakdown"], {"baseInstructions": len(base), "developerMessages": 5})
        self.assertEqual(groups["dialogue"]["chars"], 10)
        self.assertEqual(groups["toolOutput"]["chars"], 0)
        self.assertEqual(comp["totalChars"], 115)
        self.assertTrue(comp["afterCompaction"])

    def test_world_state_alone_does_not_create_composition(self):
        records = [
            {"type": "session_meta", "payload": {"id": "empty-session"}},
            {
                "type": "world_state",
                "payload": {"full": True, "state": {"host_skills": {"entry": "H" * 5000}}},
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "session.jsonl"
            path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")
            tracker = core.SessionTracker(path)
            tracker.refresh()
            comp = tracker.composition_snapshot()

        self.assertIsNone(comp)


if __name__ == "__main__":
    unittest.main()
