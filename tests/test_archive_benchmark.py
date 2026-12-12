"""Keep the captured benchmark usable and its known baseline explicit."""
import unittest
from benchmark_archive_discovery import evaluate


class ArchiveBenchmarkTests(unittest.TestCase):
    def test_captured_first_batches(self):
        self.assertEqual(evaluate(), [("Eclipse without title", None), ("Eclipse with title", 2),
                                      ("Opticks without title", None), ("Opticks with title", 2)])
