import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import book_event_finder_v4 as legacy

import api_keys


class KeyFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "BookEventFinder" / "api_keys.json"

    def test_save_reload_and_remove_preserves_legacy_keys(self):
        self.assertEqual(api_keys.load_keys(self.path), {})
        api_keys.save_keys(self.path, {"trove": "legacy-value", "smithsonian": "test-value"})
        api_keys.save_keys(self.path, {"smithsonian": "", "europeana": "new-value"})
        self.assertEqual(api_keys.load_keys(self.path), {"trove": "legacy-value", "smithsonian": "", "europeana": "new-value"})
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_invalid_input_and_corrupt_file_do_not_overwrite(self):
        api_keys.save_keys(self.path, {"smithsonian": "original"})
        with self.assertRaises(ValueError):
            api_keys.save_keys(self.path, {"smithsonian": None})
        self.assertEqual(api_keys.load_keys(self.path)["smithsonian"], "original")
        self.path.write_text("invalid json")
        with self.assertRaises(ValueError):
            api_keys.save_keys(self.path, {"smithsonian": "replacement"})
        self.assertEqual(self.path.read_text(), "invalid json")

    def test_failed_replace_keeps_old_key_and_cleans_temp_file(self):
        api_keys.save_keys(self.path, {"smithsonian": "original"})
        with patch.object(api_keys.os, "replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                api_keys.save_keys(self.path, {"smithsonian": "replacement"})
        self.assertEqual(json.loads(self.path.read_text())["smithsonian"], "original")
        self.assertEqual(list(self.path.parent.glob(".api_keys_*.tmp")), [])

    def test_stale_windows_preserve_other_key_and_reject_same_key_conflict(self):
        api_keys.save_keys(self.path, {"smithsonian": "", "europeana": "", "legacy": "keep"})
        snapshot = api_keys.load_keys(self.path)
        api_keys.save_keys(self.path, {"smithsonian": "new-a"}, expected=snapshot)
        api_keys.save_keys(self.path, {"europeana": "new-b"}, expected=snapshot)
        self.assertEqual(api_keys.load_keys(self.path), {"smithsonian": "new-a", "europeana": "new-b", "legacy": "keep"})
        with self.assertRaises(ValueError):
            api_keys.save_keys(self.path, {"smithsonian": "stale"}, expected=snapshot)
        self.assertEqual(api_keys.load_keys(self.path)["smithsonian"], "new-a")

    def test_busy_key_file_is_not_overwritten(self):
        from research_store import saved_list_lock
        api_keys.save_keys(self.path, {"smithsonian": "original"})
        with saved_list_lock(self.path):
            with self.assertRaises(OSError):
                api_keys.save_keys(self.path, {"smithsonian": "new"})
        self.assertEqual(api_keys.load_keys(self.path)["smithsonian"], "original")

    def test_legacy_writer_preserves_keys_from_new_interface(self):
        api_keys.save_keys(self.path, {"europeana": "existing"})
        with patch.object(legacy, "CONFIG_PATH", self.path):
            legacy.save_key_config({"smithsonian": "new-value"})
        self.assertEqual(api_keys.load_keys(self.path), {"europeana": "existing", "smithsonian": "new-value"})

    def test_legacy_window_only_updates_live_keys_after_save_succeeds(self):
        window = Mock()
        window.vars = {"smithsonian": Mock(get=Mock(return_value="replacement"))}
        with patch.dict(legacy.API_KEYS, {"smithsonian": "original"}, clear=True):
            with patch.object(legacy, "save_key_config", side_effect=OSError("disk error")):
                with patch.object(legacy.messagebox, "showerror"):
                    legacy.KeysWindow.save(window)
            self.assertEqual(legacy.API_KEYS["smithsonian"], "original")
            window.on_saved.assert_not_called()
            window.destroy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
