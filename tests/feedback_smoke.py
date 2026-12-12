"""Exercise real Tk feedback states with controlled collection responses."""

import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import app
import search_engine as engine


def wait_for(root, condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        root.update()
        time.sleep(0.01)
    assert condition(), "Timed out waiting for the interface"


def run():
    with tempfile.TemporaryDirectory() as directory:
        root = tk.Tk()
        root.withdraw()
        finder = app.App(root, data_dir=Path(directory))
        root.update()
        assert "Search public collections" in finder.details.get("1.0", "end")
        finder.show_saved.set(True)
        finder.render()
        assert "No saved records yet" in finder.details.get("1.0", "end")
        finder.show_saved.set(False)
        finder.render()

        style = app.ttk.Style(root)
        assert style.lookup("TButton", "background", ("active",)) == app.HOVER
        assert style.lookup("TButton", "background", ("pressed",)) != app.HOVER
        assert style.lookup("TButton", "bordercolor", ("focus",)) == app.ACCENT
        assert style.lookup("TEntry", "bordercolor", ("focus",)) == app.ACCENT

        gate = threading.Event()
        record = engine.row("archive", "a", "Diary", "https://archive.org/details/a",
                            "exact", snippet="a fire in London")

        def archive(*args, **kwargs):
            return [record], "", None

        def delpher(*args, **kwargs):
            if not gate.wait(5):
                raise TimeoutError("test did not release provider")
            raise TimeoutError()

        try:
            with patch.dict(engine.PROVIDERS, archive=archive, delpher=delpher):
                finder.text.insert("1.0", "a fire in London")
                finder.start()
                assert finder.busy and "Searching" in finder.status.get()
                assert finder.search_button.instate(["disabled"])
                assert "Searching collections" in finder.details.get("1.0", "end")
                wait_for(root, lambda: "Checked 1 of 2" in finder.status.get())
                assert float(finder.progress["value"]) == 50
                wait_for(root, lambda: bool(finder.results))
                assert finder.busy and finder.results[0]["id"] == "archive:a"
                gate.set()
                wait_for(root, lambda: not finder.busy)
            assert finder.results[0]["id"] == "archive:a"
            assert "1/2" in finder.status.get()
            assert finder.freshness.get().startswith("Search finished ")
            assert float(finder.progress["value"]) == 0
            finder.table.selection_set("0")
            root.update()
            previous_time = finder.freshness.get()
            previous_results = list(finder.results)

            def failed(*args, **kwargs):
                return {"results": [], "sources": [{"id": "archive", "status": "unavailable", "note": "Try again.", "count": 0}]}

            finder.run_search = failed
            for _ in range(2):
                finder.start()
                wait_for(root, lambda: not finder.busy)
                assert finder.results == previous_results
                assert finder.selection()["id"] == "archive:a"
                assert finder.freshness.get() == previous_time
                assert "Previous results are still shown" in finder.status.get()
                assert finder.report.count("Latest attempt") == 1
                assert "Try again" in finder.report
            finder.result_query.set("diary")
            assert finder.selection()["id"] == "archive:a"
            finder.result_query.set("missing")
            assert "No records match" in finder.details.get("1.0", "end")
            finder.result_query.set("")

            finder.run_search = lambda *args, **kwargs: {
                "results": [], "sources": [{"id": "archive", "status": "ok", "note": "", "count": 0}]}
            finder.start()
            wait_for(root, lambda: not finder.busy)
            assert "No results to show" in finder.details.get("1.0", "end")
            assert finder.results == []
            # Cancel while one collection is still running, then start another search.
            gate.clear()
            finder.run_search = engine.search
            with patch.dict(engine.PROVIDERS, archive=archive, delpher=delpher):
                finder.start()
                wait_for(root, lambda: finder.partial_started)
                finder.cancel_button.invoke()
                assert not finder.busy and "canceled" in finder.status.get()
                fresh = engine.row("wikisource", "new", "New result", "https://example.org/new")
                finder.run_search = lambda *args, **kwargs: {"results": [fresh], "sources": [
                    {"id": "wikisource", "status": "ok", "note": "", "count": 1}]}
                finder.start()
                wait_for(root, lambda: not finder.busy)
                gate.set()
                wait_for(root, lambda: finder.active_lookups == 0)
                assert [row["id"] for row in finder.results] == [fresh["id"]]
            finder.saved_path.write_text("invalid JSON", encoding="utf-8")
            finder.saved = finder.read_saved()
            finder.show_saved.set(True)
            finder.render()
            assert "Saved records could not be read" in finder.details.get("1.0", "end")
            assert finder.saved_path.read_text(encoding="utf-8") == "invalid JSON"
        finally:
            gate.set()
            finder.close()


if __name__ == "__main__":
    run()
    print("Feedback, real progress, recovery and empty states passed")
