import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import research_store as store


class ResearchStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "data" / "research_list.json"
        self.record = {"id": "archive:1", "title": "Café diary", "extra": {"note": "keep"}}

    def test_actions_are_idempotent_and_keep_unknown_entries(self):
        self.path.parent.mkdir()
        original = [{"id": "other", "future_field": [1, 2]}, "unknown entry"]
        self.path.write_text(json.dumps(original), encoding="utf-8")
        self.assertTrue(store.update_saved(self.path, self.record))
        self.assertFalse(store.update_saved(self.path, self.record))
        self.assertEqual(store.read_saved(self.path), original + [self.record])
        self.assertTrue(store.update_saved(self.path, self.record, remove=True))
        self.assertFalse(store.update_saved(self.path, self.record, remove=True))
        self.assertEqual(store.read_saved(self.path), original)

    def test_invalid_file_is_not_replaced(self):
        self.path.parent.mkdir()
        for content in (b"{broken", b'"not a list"', b"\xff"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaises(store.InvalidSavedList):
                    store.update_saved(self.path, self.record)
                self.assertEqual(self.path.read_bytes(), content)
                self.assertEqual(list(self.path.parent.glob(".research_list_*.tmp")), [])

    def test_verified_evidence_updates_latest_saved_record_and_preserves_other_fields(self):
        store.update_saved(self.path, self.record)
        latest = dict(self.record, note="added by another window")
        self.path.write_text(json.dumps([latest, {"id": "other", "note": "keep"}]), encoding="utf-8")
        evidence = {"kind": "exact", "excerpt": "some words", "matched_phrase": "some words", "evidence_url": "https://example.org/ocr"}
        self.assertTrue(store.update_saved(self.path, self.record, evidence=evidence))
        saved = store.read_saved(self.path)
        self.assertEqual(saved[0], dict(latest, **evidence, verified_passages=[evidence]))
        self.assertEqual(saved[1], {"id": "other", "note": "keep"})
        self.assertFalse(store.update_saved(self.path, self.record, evidence=evidence))
        newer = dict(evidence, excerpt="other words", matched_phrase="other words")
        self.assertTrue(store.update_saved(self.path, self.record, evidence=newer))
        self.assertEqual(store.read_saved(self.path)[0]["verified_passages"], [evidence, newer])

    def test_failed_flush_or_replace_preserves_original_and_releases_lock(self):
        store.update_saved(self.path, self.record)
        original = self.path.read_bytes()
        other = {"id": "archive:2", "title": "Another"}
        for method in ("fsync", "replace"):
            with self.subTest(method=method), patch.object(store.os, method, side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    store.update_saved(self.path, other)
                self.assertEqual(self.path.read_bytes(), original)
                self.assertEqual(list(self.path.parent.glob(".research_list_*.tmp")), [])
        self.assertTrue(store.update_saved(self.path, other))
        self.assertEqual(store.read_saved(self.path), [self.record, other])

    @unittest.skipUnless(os.name == "posix", "Unix permission check")
    def test_new_file_is_private_and_existing_permissions_are_preserved(self):
        store.update_saved(self.path, self.record)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.path.chmod(0o640)
        store.update_saved(self.path, {"id": "archive:2"})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)

    def test_another_process_cannot_overwrite_a_locked_list(self):
        store.update_saved(self.path, self.record)
        program = (
            "import sys\nfrom pathlib import Path\nimport research_store as s\n"
            "try:\n s.update_saved(Path(sys.argv[1]), {'id': 'archive:2'})\n"
            "except s.SavedListBusy:\n sys.exit(7)\n"
        )
        with store.saved_list_lock(self.path):
            result = subprocess.run([sys.executable, "-c", program, str(self.path)],
                                    cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 7, result.stderr.decode(errors="replace"))
            self.assertEqual(store.read_saved(self.path), [self.record])
        self.assertTrue(store.update_saved(self.path, {"id": "archive:2"}))
        self.assertEqual([item["id"] for item in store.read_saved(self.path)], ["archive:1", "archive:2"])


if __name__ == "__main__":
    unittest.main()
