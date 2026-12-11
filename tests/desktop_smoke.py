"""Tk interaction checks; run using Xvfb or an existing display."""

import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import app
import book_event_finder_v7 as legacy
from search_engine import row


def run():
    with tempfile.TemporaryDirectory() as tmp:
        data_dir = Path(tmp)
        root = tk.Tk()
        root.withdraw()
        result = row("wikisource", 1, "The Chronicle", "https://example.org/1",
                     "exact", year=1666, snippet="a fire in London")

        def search(payload):
            assert payload["mode"] == "exact" and payload["to_year"] == 1899
            assert payload["sources"] == ["archive", "delpher"]
            return {"results": [result], "sources": [{"id": "wikisource", "status": "ok", "note": "", "count": 1},
                                                    {"id": "archive", "status": "unavailable", "note": "Unavailable", "count": 0}],
                    "continuation": {"page": 2}}

        finder = app.App(root, data_dir=data_dir, run_search=search)
        root.deiconify()
        root.geometry("965x815")
        root.update()
        finder.search_canvas.yview_moveto(1)
        root.update()
        button = finder.search_button
        assert button.winfo_ismapped()
        assert button.winfo_rooty() + button.winfo_height() <= root.winfo_rooty() + root.winfo_height()
        root.withdraw()
        assert finder.choices["wellcome"].get()
        assert finder.checks["wellcome"].instate(["disabled"])
        finder.mode.set("topic")
        finder.update_mode()
        assert not finder.checks["wellcome"].instate(["disabled"])
        finder.mode.set("exact")
        finder.update_mode()
        finder.text.insert("1.0", "a fire in London")
        finder.start()
        deadline = time.monotonic() + 5
        while finder.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(.015)
        assert len(finder.rows) == 1 and "1/2" in finder.status.get(), finder.status.get()
        finder.table.selection_set("0")
        root.update()
        assert "a fire in London" in finder.details.get("1.0", "end")
        finder.toggle_save()
        assert finder.read_saved() == [result]
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(data_dir / "results.csv")):
            finder.export_csv()
        assert "Exact wording" in (data_dir / "results.csv").read_text()
        next_result = row("archive", "historic", "Another chronicle", "https://archive.org/details/historic",
                          "exact", year=1667, snippet="a fire in London")
        with patch.object(app.engine, "continue_archive", return_value={
            "results": [result, next_result], "order": "evidence", "continuation": None,
            "sources": [{"id": "archive", "status": "ok", "note": "Candidates 6–10 of 10.", "count": 2}],
        }):
            assert not finder.next_button.instate(["disabled"])
            finder.next_archive()
            deadline = time.monotonic() + 5
            while finder.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.015)
            assert len(finder.rows) == 2 and "Candidates 6–10 of 10." in finder.report
            assert finder.next_button.instate(["disabled"])
        finder.show_saved.set(True)
        finder.render()
        finder.table.selection_set("0")
        finder.toggle_save()
        assert finder.read_saved() == []
        finder.close()

        root = tk.Tk()
        root.withdraw()
        with patch.object(legacy.finder, "load_json", return_value={}):
            previous = legacy.App(root)
        previous.year_preset.set("Before 1700")
        previous.year_preset_selected()
        assert previous._read_years() == (0, 1699)
        previous.year_preset.set("Any time")
        previous.year_preset_selected()
        assert previous._read_years() == (-9999, 9999)
        previous.ymin.set("1550")
        assert previous.year_preset.get() == "Custom"
        previous.sort_col = "title"
        previous.sort_preset_selected()
        assert previous.sort_col is None
        root.destroy()


if __name__ == "__main__":
    run()
    print("Desktop search, evidence, save/remove, CSV and legacy presets passed")
