"""Keep reading surfaces and important visual cues distinguishable."""

import unittest

import app


def contrast(first, second):
    def luminance(color):
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                  for value in channels]
        return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


class ColorTests(unittest.TestCase):
    def test_text_contrast_on_reading_surfaces_and_controls(self):
        pairs = ((app.TEXT, app.BG), (app.TEXT, app.PANEL), (app.TEXT, app.FIELD),
                 (app.TEXT, app.BUTTON), (app.TEXT, app.HOVER), (app.TEXT, app.ALTERNATE),
                 (app.MUTED, app.PANEL), (app.MUTED, app.BUTTON),
                 (app.ACCENT, app.BG), (app.ACCENT, app.PANEL),
                 (app.FIELD, app.ACCENT), (app.FIELD, app.SELECTED), (app.FIELD, "#17483f"),
                 (app.TEXT, app.HIGHLIGHT))
        for foreground, background in pairs:
            with self.subTest(foreground=foreground, background=background):
                self.assertGreaterEqual(contrast(foreground, background), 4.5)

    def test_control_boundaries_and_selection_contrast(self):
        for foreground, background in ((app.BORDER, app.PANEL), (app.BORDER, app.FIELD),
                                       (app.SELECTED, app.FIELD), (app.SELECTED, app.ALTERNATE)):
            with self.subTest(foreground=foreground, background=background):
                self.assertGreaterEqual(contrast(foreground, background), 3)


if __name__ == "__main__":
    unittest.main()
