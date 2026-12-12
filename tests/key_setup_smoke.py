"""Exercise the key dialog without using real credentials."""

import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import api_keys
import app
import search_engine


def wait_for(root, condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    assert condition(), "Timed out waiting for key check"


def run():
    with tempfile.TemporaryDirectory() as directory:
        data_dir = Path(directory)
        api_keys.save_keys(data_dir / "api_keys.json", {"trove": "preserved"})
        root = tk.Tk()
        root.withdraw()
        finder = app.App(root, data_dir=data_dir)
        finder.open_api_keys()
        dialog = finder.key_window
        root.update()
        assert dialog.key_status["smithsonian"].get() == "No key added"
        with patch.object(app.webbrowser, "open", return_value=False):
            dialog.get_key_buttons["smithsonian"].invoke()
        assert api_keys.KEY_INFO["smithsonian"][1] in dialog.feedback.get()
        with patch.object(dialog, "clipboard_get", side_effect=tk.TclError("unavailable")):
            dialog.paste_buttons["smithsonian"].invoke()
        assert "clipboard" in dialog.feedback.get()
        with patch.object(dialog, "clipboard_get", return_value="  synthetic-key\n"):
            dialog.paste_buttons["smithsonian"].invoke()
        assert dialog.vars["smithsonian"].get() == "synthetic-key"
        assert dialog.entries[0].cget("show") == "*"
        assert "not checked" in dialog.key_status["smithsonian"].get()

        gate = threading.Event()
        def delayed(source, value):
            assert (source, value) == ("smithsonian", "synthetic-key")
            assert gate.wait(5)
        try:
            with patch.object(search_engine, "check_api_key", side_effect=delayed):
                dialog.check_buttons["smithsonian"].invoke()
                assert "Checking" in dialog.key_status["smithsonian"].get()
                dialog.vars["smithsonian"].set("replacement")
                gate.set()
                wait_for(root, lambda: not dialog.check_buttons["smithsonian"].instate(["disabled"]))
                assert "not checked" in dialog.key_status["smithsonian"].get()
        finally:
            gate.set()

        rejected = HTTPError("https://example.org/?key=secret", 401, "invalid", {}, None)
        with patch.object(search_engine, "check_api_key", side_effect=rejected):
            dialog.check_buttons["smithsonian"].invoke()
            wait_for(root, lambda: not dialog.check_buttons["smithsonian"].instate(["disabled"]))
        assert "rejected" in dialog.key_status["smithsonian"].get()
        assert "secret" not in dialog.key_status["smithsonian"].get()
        with patch.object(search_engine, "check_api_key", return_value=None):
            dialog.check_buttons["smithsonian"].invoke()
            wait_for(root, lambda: not dialog.check_buttons["smithsonian"].instate(["disabled"]))
        assert "accepted" in dialog.key_status["smithsonian"].get()

        # A result from a closed dialog must not change the newly opened one.
        gate = threading.Event()
        finished = threading.Event()
        def closing_check(source, value):
            assert gate.wait(5)
            finished.set()
        try:
            with patch.object(search_engine, "check_api_key", side_effect=closing_check):
                dialog.check_buttons["smithsonian"].invoke()
                dialog.destroy()
                finder.open_api_keys()
                dialog = finder.key_window
                gate.set()
                wait_for(root, finished.is_set)
                deadline = time.monotonic() + .2
                while time.monotonic() < deadline:
                    root.update()
                    time.sleep(.01)
                assert dialog.key_status["smithsonian"].get() == "No key added"
        finally:
            gate.set()
        dialog.vars["smithsonian"].set("replacement")
        dialog.save()
        assert api_keys.load_keys(finder.keys_path) == {"trove": "preserved", "smithsonian": "replacement", "europeana": ""}
        assert finder.choices["smithsonian"].get()
        # Two dialogs opened from the same snapshot preserve distinct changes.
        first = app.ApiKeysWindow(finder)
        second = app.ApiKeysWindow(finder)
        first.vars["smithsonian"].set("new-one")
        second.vars["europeana"].set("new-two")
        first.save()
        second.save()
        stored = api_keys.load_keys(finder.keys_path)
        assert stored["smithsonian"] == "new-one" and stored["europeana"] == "new-two"
        # A conflicting edit to the same field is rejected instead of overwriting.
        first = app.ApiKeysWindow(finder)
        second = app.ApiKeysWindow(finder)
        first.vars["smithsonian"].set("updated")
        second.vars["smithsonian"].set("stale")
        first.save()
        with patch.object(app.messagebox, "showerror") as error:
            second.save()
            error.assert_called_once()
        assert api_keys.load_keys(finder.keys_path)["smithsonian"] == "updated"
        second.destroy()
        finder.close()


if __name__ == "__main__":
    run()
    print("Paste, key checks, stale results and saving passed")
