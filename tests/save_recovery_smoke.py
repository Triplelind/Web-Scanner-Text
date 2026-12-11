"""Check saved-record actions when another window changes the list."""

import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import app
import research_store
import search_engine


def run():
    with tempfile.TemporaryDirectory() as directory:
        root = tk.Tk()
        root.withdraw()
        finder = app.App(root, data_dir=Path(directory))
        record = search_engine.row("wellcome", "diary", "Diary", "https://example.org/diary")
        finder.results = [record]
        finder.report = "Test collection"
        finder.render()
        finder.table.selection_set("0")
        root.update()
        assert finder.buttons["saved"].cget("text") == "Save record"

        research_store.update_saved(finder.saved_path, record)
        finder.toggle_save()
        assert finder.read_saved() == [record]
        assert finder.status.get() == "Already in saved list."
        assert finder.buttons["saved"].cget("text") == "Remove saved"

        research_store.update_saved(finder.saved_path, record, remove=True)
        finder.toggle_save()
        assert finder.read_saved() == []
        assert finder.status.get() == "Already removed from saved list."
        assert finder.buttons["saved"].cget("text") == "Save record"

        with research_store.saved_list_lock(finder.saved_path):
            with patch.object(app.messagebox, "showerror") as error:
                finder.toggle_save()
            error.assert_called_once()
            assert "another window" in finder.status.get()
            assert finder.read_saved() == []
        finder.toggle_save()
        assert finder.read_saved() == [record]
        finder.close()


if __name__ == "__main__":
    run()
    print("Saved-list recovery and stale-window actions passed")
