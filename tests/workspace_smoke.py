"""Exercise result sorting and collection selection in a graphical session."""
import csv
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import app
from search_engine import row


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root = tk.Tk()
        finder = app.App(root, data_dir=Path(tmp))
        root.update()
        finder.mode.set("topic")
        finder.update_mode()
        finder.select_collections(True)
        assert all(finder.choices[key].get() for key, widget in finder.checks.items()
                   if not widget.instate(["disabled"]))
        assert not finder.choices["smithsonian"].get()  # No API key.
        finder.select_collections(False)
        assert not any(finder.choices[key].get() for key, widget in finder.checks.items()
                       if not widget.instate(["disabled"]))
        finder.choices["wellcome"].set(True)
        finder.mode.set("exact")
        finder.update_mode()
        finder.select_collections(False)
        assert finder.choices["wellcome"].get()  # Retained for other modes.

        finder.results = [
            row("wellcome", "a", "Zebra", "https://example.org/a", year=1800, downloads=10),
            row("archive", "b", "Alpha", "https://example.org/b", year=None, downloads=None),
            row("archive", "c", "Beta", "https://example.org/c", year=1700, downloads=2),
        ]
        finder.report = "Example collection"
        finder.render()
        finder.table.selection_set("0")
        root.tk.call(finder.table.heading("year", "command"))
        assert [r["title"] for r in finder.rows] == ["Beta", "Zebra", "Alpha"]
        assert finder.table.heading("year", "text").endswith("▲")
        assert finder.selection()["title"] == "Zebra"
        finder.sort_by("year")
        assert [r["title"] for r in finder.rows] == ["Zebra", "Beta", "Alpha"]
        finder.sort_by("year")
        assert [r["title"] for r in finder.rows] == ["Zebra", "Alpha", "Beta"]
        finder.sort_by("downloads")
        assert [r["title"] for r in finder.rows] == ["Beta", "Zebra", "Alpha"]
        finder.result_query.set("archive")
        assert [r["title"] for r in finder.rows] == ["Beta", "Alpha"]
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(Path(tmp) / "results.csv")):
            finder.export_csv()
        with (Path(tmp) / "results.csv").open(encoding="utf-8-sig", newline="") as file:
            assert [r["title"] for r in csv.DictReader(file)] == ["Beta", "Alpha"]
        finder.table.focus_force()
        root.update()
        finder.table.event_generate("<Control-f>")
        root.update()
        assert root.focus_get() == finder.filter_entry
        finder.filter_entry.event_generate("<Escape>")
        root.update()
        assert finder.result_query.get() == ""
        with patch.object(finder, "open_link") as open_link:
            finder.table.focus_force()
            root.update()
            finder.table.event_generate("<Return>")
            root.update()
            open_link.assert_called_once_with("url")
        finder.close()


if __name__ == "__main__":
    run()
    print("Collection selection, sorting, filtering and export passed")
