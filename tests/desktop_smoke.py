"""Tk interaction checks; run using Xvfb or an existing display."""

import csv
import json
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
                     "exact", year=1666, snippet="📚 a fire in London", terms=("chronicle", "fire"))
        result["matched_phrase"] = "a fire in London"

        def highlighted():
            ranges = finder.details.tag_ranges("highlight")
            return [finder.details.get(ranges[i], ranges[i + 1]) for i in range(0, len(ranges), 2)]

        def search(payload, api_keys=None):
            assert payload["mode"] == "exact" and payload["to_year"] == 1899
            assert payload["sources"] == ["archive", "delpher"]
            return {"results": [result], "sources": [{"id": "wikisource", "status": "ok", "note": "", "count": 1},
                                                    {"id": "archive", "status": "unavailable", "note": "Unavailable", "count": 0}],
                    "continuation": {"page": 2}}

        finder = app.App(root, data_dir=data_dir, run_search=search)
        assert not finder.choices["loc"].get() and not finder.choices["locmanuscripts"].get()
        assert not finder.choices["crossref"].get() and not finder.choices["artic"].get()
        assert finder.checks["crossref"].instate(["disabled"]) and finder.checks["artic"].instate(["disabled"])
        with patch.object(app.tkfont, "families", return_value=("Sans Forgetica",)):
            finder.style()
            assert root.tk.splitlist(app.ttk.Style(root).lookup("Header.TLabel", "font"))[0] == "Sans Forgetica"
        with patch.object(app.tkfont, "families", return_value=()):
            finder.style()
            assert root.tk.splitlist(app.ttk.Style(root).lookup("Header.TLabel", "font"))[0] == "TkDefaultFont"
        finder.style()
        root.deiconify()
        root.geometry("965x815")
        root.update()
        deadline = time.monotonic() + 1
        while root.winfo_height() != 815 and time.monotonic() < deadline:
            root.update()
            time.sleep(.01)
        compact_window_height = root.winfo_height()
        compact_details_height = finder.details.winfo_height()
        root.geometry("965x915")
        root.update()
        # Hosted desktops may constrain or defer the requested window size.
        deadline = time.monotonic() + 1
        while root.winfo_height() <= compact_window_height and time.monotonic() < deadline:
            root.update()
            time.sleep(.01)
        if root.winfo_height() > compact_window_height:
            assert finder.details.winfo_height() > compact_details_height, (
                f"Window: {compact_window_height} -> {root.winfo_height()}; "
                f"details: {compact_details_height} -> {finder.details.winfo_height()}"
            )
        root.geometry("965x815")
        root.update()
        button = finder.search_button
        assert button.winfo_ismapped()
        assert button.winfo_rooty() + button.winfo_height() <= root.winfo_rooty() + root.winfo_height()
        assert button.winfo_rooty() >= finder.search_canvas.winfo_rooty() + finder.search_canvas.winfo_height()
        copy = finder.buttons["copy"]
        assert copy.winfo_ismapped() and copy.instate(["disabled"])
        assert copy.winfo_rootx() + copy.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        for action in finder.buttons.values():
            assert action.winfo_ismapped()
            assert action.winfo_rootx() + action.winfo_width() <= action.master.winfo_rootx() + action.master.winfo_width()
            assert action.winfo_width() >= action.winfo_reqwidth(), action.cget("text")
        style = app.ttk.Style(root)
        original_font = style.lookup("TButton", "font")
        original_menu_font = style.lookup("TMenubutton", "font")
        question_button = finder.questions_menu.master
        try:
            style.configure("TButton", font=("TkDefaultFont", 14))
            style.configure("TMenubutton", font=("TkDefaultFont", 14))
            root.update()
            for action in (*finder.buttons.values(), finder.next_button, finder.explore_button):
                assert action.winfo_ismapped()
                assert action.winfo_width() >= action.winfo_reqwidth(), action.cget("text")
                assert action.winfo_rootx() + action.winfo_width() <= action.master.winfo_rootx() + action.master.winfo_width()
            assert question_button.winfo_ismapped()
            assert question_button.winfo_width() >= question_button.winfo_reqwidth()
            assert question_button.winfo_rootx() + question_button.winfo_width() <= finder.search_canvas.winfo_rootx() + finder.search_canvas.winfo_width()
        finally:
            style.configure("TButton", font=original_font)
            style.configure("TMenubutton", font=original_menu_font)
            root.update()
        assert finder.next_button.winfo_width() >= finder.next_button.winfo_reqwidth()
        assert finder.explore_button.winfo_width() >= finder.explore_button.winfo_reqwidth()
        # Each question is editable and leaves the user's source and date choices alone.
        assert question_button.winfo_ismapped()
        assert question_button.winfo_width() >= question_button.winfo_reqwidth()
        assert question_button.winfo_rootx() + question_button.winfo_width() <= finder.search_canvas.winfo_rootx() + finder.search_canvas.winfo_width()
        original_sources = {key: value.get() for key, value in finder.choices.items()}
        finder.mode.set("topic")
        finder.hint.set("old title hint")
        expected = (
            "Lord, what do you want me to do?",
            "What have I done for Christ?",
            "What am I doing for Christ?",
            "What ought I to do for Christ?",
            "Who are you, Lord, and who am I?",
            "What is more delightful than the voice of the Lord calling to us?",
        )
        with patch.object(finder, "start") as search_now:
            for index, question in enumerate(expected):
                finder.questions_menu.invoke(index)
                assert finder.mode.get() == "exact"
                assert finder.text.get("1.0", "end-1c") == question
                assert finder.hint.get() == ""
                app.engine.validate({"mode": "exact", "query": question, "sources": ["archive"]})
            topics = ("Francis of Assisi", "Ignatius Loyola Spiritual Exercises",
                      "Rule of Saint Benedict", "Acts of the Apostles")
            for index, topic in enumerate(topics, start=7):
                finder.questions_menu.invoke(index)
                assert finder.mode.get() == "topic"
                assert finder.text.get("1.0", "end-1c") == topic
                app.engine.validate({"mode": "topic", "query": topic, "sources": ["wellcome"]})
            search_now.assert_not_called()
        assert {key: value.get() for key, value in finder.choices.items()} == original_sources
        assert finder.hi.get() == "1899"
        finder.text.delete("1.0", "end")
        finder.mode.set("exact")
        finder.update_mode()
        finder.text.insert("1.0", "some phrase")
        finder.text.focus_force()
        root.update()
        with patch.object(finder, "start") as start:
            finder.text.event_generate("<Control-Return>")
            start.assert_called_once()
        assert finder.text.get("1.0", "end-1c") == "some phrase"
        finder.text.delete("1.0", "end")
        root.withdraw()
        finder.mode.set("topic")
        finder.update_mode()
        assert finder.checks["smithsonian"].instate(["disabled"])
        assert finder.checks["europeana"].instate(["disabled"])
        finder.open_api_keys()
        dialog = finder.key_window
        assert all(entry.cget("show") == "*" for entry in dialog.entries)
        with patch.object(app.webbrowser, "open") as open_link:
            dialog.get_key_buttons["smithsonian"].invoke()
            open_link.assert_called_once_with("https://api.data.gov/signup/")
        with patch.object(app.webbrowser, "open") as open_link:
            dialog.get_key_buttons["europeana"].invoke()
            open_link.assert_called_once_with("https://api.europeana.eu/en")
        dialog.vars["smithsonian"].set("  test-key  ")
        dialog.save()
        assert finder.has_api_key("smithsonian") and finder.choices["smithsonian"].get()
        assert not finder.checks["smithsonian"].instate(["disabled"])
        captured = {}
        def keyed_search(payload, api_keys=None):
            captured.update(payload=payload, keys=api_keys)
            return {"results": [], "sources": [{"id": "smithsonian", "status": "ok", "note": "", "count": 0}]}
        finder.run_search = keyed_search
        finder.text.insert("1.0", "diary")
        finder.start()
        deadline = time.monotonic() + 5
        while finder.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(.015)
        assert "smithsonian" in captured["payload"]["sources"]
        assert captured["keys"]["smithsonian"] == "test-key"
        finder.text.delete("1.0", "end")
        finder.run_search = search
        finder.open_api_keys()
        dialog = finder.key_window
        dialog.vars["europeana"].set("bad key")
        with patch.object(app.messagebox, "showerror") as error:
            dialog.save()
            error.assert_called_once()
        assert not finder.has_api_key("europeana")
        dialog.vars["smithsonian"].set("")
        dialog.vars["europeana"].set("")
        dialog.save()
        assert not finder.has_api_key("smithsonian") and finder.checks["smithsonian"].instate(["disabled"])
        finder.mode.set("exact")
        finder.update_mode()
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
        assert highlighted() == ["Chronicle", "a fire in London"]
        finder.buttons["copy"].invoke()
        assert root.clipboard_get() == "https://example.org/1"
        with patch.object(root, "clipboard_clear", side_effect=tk.TclError("unavailable")):
            finder.copy_link()
            assert finder.status.get() == "Could not copy the link."
        finder.saved_path.write_text("damaged JSON", encoding="utf-8")
        with patch.object(app.messagebox, "showerror") as error:
            finder.toggle_save()
            error.assert_called_once()
        assert finder.saved_path.read_text(encoding="utf-8") == "damaged JSON"
        finder.saved_path.unlink()
        finder.toggle_save()
        assert finder.read_saved() == [result]
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(data_dir / "results.csv")):
            finder.export_csv()
        assert "Exact wording" in (data_dir / "results.csv").read_text()
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(data_dir / "results.csv")):
            with patch.object(app, "write_results_csv", side_effect=UnicodeError("bad text")):
                with patch.object(app.messagebox, "showerror") as error:
                    finder.export_csv()
                    error.assert_called_once()
        assert "Exact wording" in (data_dir / "results.csv").read_text()
        next_result = row("archive", "historic", "Another chronicle", "https://archive.org/details/historic",
                          "exact", author="Alice", year=1667, snippet="a fire in London")
        with patch.object(app.engine, "continue_archive", return_value={
            "results": [result, next_result], "order": "evidence", "continuation": None,
            "sources": [{"id": "archive", "status": "ok", "note": "Candidates 6–10 of 10.", "count": 2}],
        }):
            assert not finder.next_button.instate(["disabled"])
            finder.result_query.set("chronicle")
            finder.next_archive()
            deadline = time.monotonic() + 5
            while finder.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.015)
            assert len(finder.rows) == 2 and "Candidates 6–10 of 10." in finder.report
            assert finder.result_query.get() == "chronicle"
            assert finder.next_button.instate(["disabled"])
        finder.continuation = {"page": 2}
        finder.update_next_button()
        with patch.object(app.engine, "continue_archive", return_value={
            "results": [next_result], "order": "evidence", "continuation": None,
            "sources": [{"id": "archive", "status": "ok", "note": "Candidates 11–15 of 15.", "count": 1}],
        }) as explore:
            finder.explore_button.invoke()
            assert finder.busy and "unchecked Archive batch" in finder.status.get()
            deadline = time.monotonic() + 5
            while finder.busy and time.monotonic() < deadline:
                root.update()
                time.sleep(.015)
            explore.assert_called_once_with({"page": 2}, explore=True)
            assert "Candidates 11–15 of 15." in finder.report
            assert finder.explore_button.instate(["disabled"])
        finder.result_query.set("ALICE")
        assert [r["title"] for r in finder.rows] == ["Another chronicle"]
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(data_dir / "filtered.csv")):
            finder.export_csv()
        with (data_dir / "filtered.csv").open(encoding="utf-8-sig", newline="") as file:
            assert [r["title"] for r in csv.DictReader(file)] == ["Another chronicle"]
        finder.result_query.set("1667")
        assert len(finder.rows) == 1 and finder.rows[0]["author"] == "Alice"
        finder.result_query.set("WIKISOURCE")
        assert len(finder.rows) == 1 and finder.rows[0]["source"] == "wikisource"
        finder.results.append(row("wellcome", "accent", "Cafe\u0301 diary", "https://example.org/3"))
        finder.result_query.set("CAFÉ")
        assert len(finder.rows) == 1 and finder.rows[0]["id"] == "wellcome:accent"
        finder.result_query.set("not found")
        assert not finder.rows and finder.buttons["copy"].instate(["disabled"])
        unsafe = row("wellcome", "unsafe", "Unsafe link", "javascript:alert(1)")
        finder.results.append(unsafe)
        finder.result_query.set("unsafe link")
        finder.table.selection_set("0")
        root.update()
        assert finder.buttons["copy"].instate(["disabled"])
        finder.copy_link()
        assert root.clipboard_get() == "https://example.org/1"
        finder.results.remove(unsafe)
        finder.filter.set("Related excerpt")
        finder.result_query.set("chronicle")
        assert not finder.rows
        finder.filter.set("All evidence")
        finder.result_query.set("wikisource")
        finder.show_saved.set(True)
        finder.render()
        assert len(finder.rows) == 1 and finder.rows[0]["source"] == "wikisource"
        finder.table.selection_set("0")
        root.update()
        assert highlighted() == ["Chronicle", "a fire in London"]
        finder.toggle_save()
        assert finder.read_saved() == []
        finder.show_saved.set(False)
        finder.result_query.set("old unmatched filter")
        finder.start()
        deadline = time.monotonic() + 5
        while finder.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(.015)
        assert finder.result_query.get() == "" and len(finder.rows) == 1
        legacy_record = row("nationalarchives", "old", "Religious diary", "https://example.org/old",
                            author="Cambridge University Library", snippet="Dates: 1793–1819",
                            terms=("religious", "diary"))
        original = json.dumps([legacy_record])
        finder.saved_path.write_text(original, encoding="utf-8")
        finder.saved = finder.read_saved()
        finder.show_saved.set(True)
        finder.result_query.set("Cambridge University Library")
        finder.render()
        assert len(finder.rows) == 1
        finder.table.selection_set("0")
        root.update()
        details = finder.details.get("1.0", "end")
        assert "Held by: Cambridge University Library" in details
        assert "Author: Cambridge University Library" not in details
        assert "document text was not confirmed" in details
        assert "Dates: 1793–1819" in details
        assert highlighted() == ["Religious", "diary"]
        assert finder.saved_path.read_text(encoding="utf-8") == original
        with patch.object(finder, "start") as search_related:
            finder.related()
            search_related.assert_called_once()
        assert finder.text.get("1.0", "end-1c") == "Religious diary"
        with patch.object(app.filedialog, "asksaveasfilename", return_value=str(data_dir / "legacy.csv")):
            finder.export_csv()
        with (data_dir / "legacy.csv").open(encoding="utf-8-sig", newline="") as file:
            exported = next(csv.DictReader(file))
        assert exported["author"] == "" and exported["held_by"] == "Cambridge University Library"
        finder.result_query.set("")
        finder.results = [row("nationalarchives", "diary", "Religious diary", "https://example.org/2",
                              snippet="Dates: 1793–1819")]
        finder.show_saved.set(False)
        finder.render()
        finder.table.selection_set("0")
        with patch.object(finder, "start") as search_related:
            finder.related()
            search_related.assert_called_once()
        assert finder.text.get("1.0", "end-1c") == "Religious diary"
        app.api_keys.save_keys(finder.keys_path, {"europeana": "saved-key"})
        finder.close()

        root = tk.Tk()
        root.withdraw()
        reopened = app.App(root, data_dir=data_dir, run_search=search)
        reopened.mode.set("topic")
        reopened.update_mode()
        assert reopened.choices["europeana"].get()
        assert not reopened.checks["europeana"].instate(["disabled"])
        reopened.keys_path.write_text("damaged JSON", encoding="utf-8")
        with patch.object(app.messagebox, "showerror") as error:
            reopened.open_api_keys()
            error.assert_called_once()
        reopened.keys_path.write_text("{}", encoding="utf-8")
        reopened.open_api_keys()
        assert reopened.key_window.winfo_exists()
        assert reopened.checks["europeana"].instate(["disabled"])
        reopened.close()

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
