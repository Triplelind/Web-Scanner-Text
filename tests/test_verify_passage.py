"""Contract checks for verifying a phrase against one Archive record."""
import unittest
from unittest.mock import patch

import search_engine as engine


class VerifyPassageTests(unittest.TestCase):
    def setUp(self):
        self.record = engine.row("archive", "book-123", "Test scan", "https://archive.org/details/book-123")

    def test_verifies_exact_words_in_selected_public_ocr(self):
        ocr = "📚 Historical fire in Lon-\ndon was reported here."
        url = "https://archive.org/download/book-123/book-123_djvu.txt"
        with patch.object(engine, "public_ocr", return_value=(ocr, url)) as fetch:
            result = engine.verify_archive_passage(self.record, "fire in London")
        fetch.assert_called_once_with("book-123")
        self.assertEqual(result["status"], "found")
        self.assertIn("fire in London", result["excerpt"])
        self.assertEqual(result["evidence_url"], url)
        self.assertEqual(self.record["kind"], "catalog")

    def test_missing_words_and_unavailable_ocr_are_distinct(self):
        with patch.object(engine, "public_ocr", return_value=("A fire outside the old city of London.", "https://archive.org/x")):
            self.assertEqual(engine.verify_archive_passage(self.record, "fire in London")["status"], "not_found")
        for response in (("", ""), OSError("offline"), ValueError("over limit")):
            with self.subTest(response=response), patch.object(engine, "public_ocr", side_effect=response if isinstance(response, Exception) else None, return_value=response):
                result = engine.verify_archive_passage(self.record, "fire in London")
                self.assertEqual(result, {"status": "unavailable", "excerpt": "", "evidence_url": ""})

    def test_restricted_files_and_invalid_requests_do_not_fetch_text(self):
        restricted = {"metadata": {"access-restricted-item": "true"}, "files": [
            {"format": "DjVuTXT", "name": "book_djvu.txt", "size": "100"}]}
        with patch.object(engine, "get_json", return_value=restricted), patch.object(engine, "read") as fetch:
            self.assertEqual(engine.verify_archive_passage(self.record, "fire in London")["status"], "unavailable")
            fetch.assert_not_called()
        bad_records = [{"id": "archive:../private", "source": "archive"},
                       {"id": "archive:book-123", "source": "wellcome"},
                       {"id": "archive:", "source": "archive"}]
        with patch.object(engine, "public_ocr") as fetch:
            for record in bad_records:
                with self.subTest(record=record), self.assertRaises(ValueError):
                    engine.verify_archive_passage(record, "fire in London")
            with self.assertRaises(ValueError):
                engine.verify_archive_passage(self.record, "oneword")
            fetch.assert_not_called()

    def test_match_that_exceeds_excerpt_limit_is_not_claimed_as_absent(self):
        with patch.object(engine, "public_ocr", return_value=("fire" + "." * 700 + "London", "https://archive.org/x")):
            result = engine.verify_archive_passage(self.record, "fire London")
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["excerpt"], "")


if __name__ == "__main__":
    unittest.main()
