import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import search_engine


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "research.csv"
        self.row = search_engine.row("wellcome", "diary", "=Diary", "https://example.org/diary", year=1781)

    def test_export_preserves_format_and_escapes_spreadsheet_formulas(self):
        app.write_results_csv(self.path, [self.row])
        with self.path.open(encoding="utf-8-sig", newline="") as file:
            records = list(csv.DictReader(file))
        self.assertEqual(records[0]["title"], "'=Diary")
        self.assertEqual(records[0]["source"], "Wellcome Collection")
        self.assertEqual(records[0]["year"], "1781")

    def test_failed_export_does_not_replace_existing_file(self):
        self.path.write_bytes(b"original research")
        with patch.object(app.os, "replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                app.write_results_csv(self.path, [self.row])
        self.assertEqual(self.path.read_bytes(), b"original research")
        self.assertEqual(list(self.path.parent.glob(".book_finder_*.tmp")), [])

    def test_csv_writer_error_does_not_replace_existing_file(self):
        self.path.write_bytes(b"original research")
        with patch.object(app.csv, "writer") as make_writer:
            make_writer.return_value.writerow.side_effect = [None, csv.Error("bad row")]
            with self.assertRaises(csv.Error):
                app.write_results_csv(self.path, [self.row])
        self.assertEqual(self.path.read_bytes(), b"original research")
        self.assertEqual(list(self.path.parent.glob(".book_finder_*.tmp")), [])

    @unittest.skipUnless(hasattr(os, "symlink"), "symbolic links unavailable")
    def test_existing_symlink_and_permissions_are_preserved(self):
        self.path.write_text("old", encoding="utf-8")
        link = self.path.parent / "link.csv"
        try:
            link.symlink_to(self.path)
        except OSError as exc:
            self.skipTest(f"symbolic link unavailable: {exc}")
        if os.name == "posix":
            self.path.chmod(0o640)
        app.write_results_csv(link, [self.row])
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.read_bytes(), self.path.read_bytes())
        if os.name == "posix":
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)


if __name__ == "__main__":
    unittest.main()
