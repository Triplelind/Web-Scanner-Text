import unittest

from app import highlight_spans


class HighlightTests(unittest.TestCase):
    def test_terms_match_whole_words_and_keep_unicode_offsets(self):
        text = "📚 Cafe\u0301 and CAFÉ: sunlight, sun."
        spans = highlight_spans(text, ["café", "sun"])
        self.assertEqual([text[start:end] for start, end in spans], ["Cafe\u0301", "CAFÉ", "sun"])

    def test_exact_phrase_preserves_punctuation_and_ignores_unrelated_words(self):
        text = "The fire. A FIRE, in London! A fire in London."
        spans = highlight_spans(text, ["fire"], "a fire in London")
        self.assertEqual([text[start:end] for start, end in spans], ["A FIRE, in London", "A fire in London"])
        self.assertEqual(highlight_spans(text, ["fire"], "fire in Paris"), [])

    def test_overlapping_phrases_and_short_words(self):
        text = "To be or not to be or not."
        spans = highlight_spans(text, phrase="to be or not")
        self.assertEqual([text[start:end] for start, end in spans], ["To be or not", "to be or not"])
        self.assertEqual(highlight_spans("a a a", phrase="a a"), [(0, 5)])
        self.assertEqual(highlight_spans("Unrelated text"), [])


if __name__ == "__main__":
    unittest.main()
