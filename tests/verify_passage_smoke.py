"""Desktop checks for verification, feedback, and dialog lifecycle."""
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
    assert condition(), "Timed out waiting for verification"


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root = tk.Tk()
        finder = app.App(root, data_dir=Path(tmp))
        root.geometry("965x815")
        archive = engine.row("archive", "book", "The book", "https://archive.org/details/book")
        other = engine.row("wellcome", "a", "Other", "https://example.org/other")
        finder.results = [archive, other]
        finder.report = "Test"
        finder.render()
        root.update()
        assert finder.verify_button.instate(["disabled"])
        finder.table.selection_set("1")
        root.update()
        assert finder.verify_button.instate(["disabled"])
        finder.table.selection_set("0")
        root.update()
        assert not finder.verify_button.instate(["disabled"])
        assert finder.verify_button.winfo_ismapped()
        assert finder.verify_button.winfo_rooty() + finder.verify_button.winfo_height() <= root.winfo_rooty() + root.winfo_height()
        finder.verify_button.invoke()
        dialog = finder.verify_window
        dialog.phrase.set("single")
        dialog.start()
        assert "2–24 words" in dialog.feedback.get()
        dialog.phrase.set("fire in London")
        gate, started = threading.Event(), threading.Event()
        def read_ocr(identifier):
            assert identifier == "book"
            started.set()
            assert gate.wait(5)
            return "📚 The fire in London was recorded.", "https://archive.org/download/book/book_djvu.txt"
        with patch.object(engine, "public_ocr", side_effect=read_ocr):
            dialog.start()
            wait_for(root, started.is_set)
            assert dialog.entry.instate(["disabled"])
            assert dialog.verify_button.instate(["disabled"])
            gate.set()
            wait_for(root, lambda: not dialog.verify_button.instate(["disabled"]))
        assert "Matching words found" in dialog.feedback.get()
        ranges = dialog.excerpt.tag_ranges("highlight")
        assert len(ranges) == 2 and dialog.excerpt.get(ranges[0], ranges[1]) == "fire in London"
        assert not dialog.ocr_button.instate(["disabled"])
        assert archive["kind"] == "catalog" and not finder.saved
        dialog.phrase.set("other words")
        assert dialog.ocr_button.instate(["disabled"]) and not dialog.excerpt.get("1.0", "end-1c")
        with patch.object(engine, "public_ocr", return_value=("Nothing here", "https://archive.org/download/book/book_djvu.txt")):
            dialog.start()
            wait_for(root, lambda: not dialog.verify_button.instate(["disabled"]))
        assert "No matching passage" in dialog.feedback.get()
        with patch.object(engine, "public_ocr", side_effect=TimeoutError()):
            dialog.start()
            wait_for(root, lambda: not dialog.verify_button.instate(["disabled"]))
        assert "unavailable" in dialog.feedback.get()
        assert dialog.ocr_button.instate(["disabled"])

        # A completed request must not affect a replacement dialog.
        gate, started = threading.Event(), threading.Event()
        def delayed(_identifier):
            started.set()
            assert gate.wait(5)
            return "other words", "https://archive.org/download/book/book_djvu.txt"
        with patch.object(engine, "public_ocr", side_effect=delayed):
            dialog.start()
            wait_for(root, started.is_set)
            old_token = dialog.token
            dialog.destroy()
            finder.open_verifier()
            replacement = finder.verify_window
            assert replacement.token is not old_token
            queued = threading.Event()
            put = finder.inbox.put

            def track_delivery(event):
                put(event)
                if event[0] == "verify_passage" and event[1] is old_token:
                    queued.set()

            with patch.object(finder.inbox, "put", side_effect=track_delivery), \
                    patch.object(replacement, "finish", wraps=replacement.finish) as finish:
                gate.set()
                wait_for(root, lambda: queued.is_set() and finder.inbox.empty())
                finish.assert_not_called()
            assert "Check the wording" in replacement.feedback.get()
        replacement.destroy()
        app.research_store.update_saved(finder.saved_path, archive)
        saved_before = finder.saved_path.read_bytes()
        finder.saved = finder.read_saved()
        finder.show_saved.set(True)
        finder.render()
        finder.table.selection_set("0")
        root.update()
        finder.verify_button.invoke()
        saved_dialog = finder.verify_window
        saved_dialog.phrase.set("fire in London")
        with patch.object(engine, "public_ocr", return_value=("fire in London", "https://archive.org/download/book/book_djvu.txt")):
            saved_dialog.start()
            wait_for(root, lambda: not saved_dialog.verify_button.instate(["disabled"]))
        assert "Matching words found" in saved_dialog.feedback.get()
        assert finder.saved_path.read_bytes() == saved_before
        assert not saved_dialog.save_button.instate(["disabled"])
        saved_dialog.save_button.invoke()
        saved = finder.read_saved()[0]
        assert saved["kind"] == "exact" and saved["matched_phrase"] == "fire in London"
        assert saved["excerpt"] == "fire in London"
        assert saved["evidence_url"] == "https://archive.org/download/book/book_djvu.txt"
        assert saved["title"] == archive["title"] and saved["url"] == archive["url"]
        saved_dialog.phrase.set("another fire")
        with patch.object(engine, "public_ocr", return_value=("another fire", "https://archive.org/download/book/book_djvu.txt")):
            saved_dialog.start()
            wait_for(root, lambda: not saved_dialog.verify_button.instate(["disabled"]))
        saved_dialog.save_button.invoke()
        saved = finder.read_saved()[0]
        assert [p["matched_phrase"] for p in saved["verified_passages"]] == ["fire in London", "another fire"]
        finder.table.selection_set("0")
        root.update()
        assert "Earlier verified passages:" in finder.details.get("1.0", "end")
        assert "fire in London" in finder.details.get("1.0", "end")
        previous_end_year = finder.hi.get()
        saved_dialog.search_title()
        assert finder.mode.get() == "topic" and finder.text.get("1.0", "end-1c") == "The book"
        assert finder.choices["archive"].get() and finder.hi.get() == previous_end_year
        finder.close()


if __name__ == "__main__":
    run()
    print("Passage verification, outcomes and dialog lifecycle passed")
