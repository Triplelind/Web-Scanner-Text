"""Book & Archive Finder desktop application: python3 app.py."""

import csv
import os
import queue
import stat
import sys
import tempfile
import threading
import tkinter as tk
import unicodedata
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from urllib.error import HTTPError
from urllib.parse import urlsplit

import api_keys
import research_store
import search_engine as engine
from collection_config import COLLECTIONS

BG, PANEL, FIELD = "#e9ede9", "#f6f7f2", "#ffffff"
TEXT, MUTED, ACCENT = "#1b2c2a", "#455b56", "#215f56"
BORDER, BUTTON, HOVER = "#71877e", "#e1eae4", "#ccdfd2"
SELECTED, ALTERNATE, GOLD = ACCENT, "#eef4ef", "#8a5a1a"
HIGHLIGHT = "#ffec9b"
DATA = Path.home() / "BookEventFinder"
KINDS = {"exact": "Exact wording", "translated": "Translated wording", "text": "Related excerpt", "catalog": "Catalog record"}
RESULT_COLUMNS = {"title": "Title", "source": "Collection", "kind": "Evidence", "year": "Year", "downloads": "Downloads"}
MODES = {
    "exact": ("Exact passage", "Enter a distinctive phrase of 2–24 words.", "it was the best of times"),
    "related": ("Related texts", "Paste a passage to look for related texts and catalog records.",
                "The Great Fire of London started in Pudding Lane in 1666 and destroyed much of the city."),
    "topic": ("Collection search", "Look up a title, author, place, event, or object.", "illuminated manuscript"),
}


QUESTIONS_TO_EXPLORE = (
    "Lord, what do you want me to do?",
    "What have I done for Christ?",
    "What am I doing for Christ?",
    "What ought I to do for Christ?",
    "Who are you, Lord, and who am I?",
    "What is more delightful than the voice of the Lord calling to us?",
)

SOURCES_TO_EXPLORE = (
    ("Francis of Assisi", "Francis of Assisi"),
    ("Ignatius and the Spiritual Exercises", "Ignatius Loyola Spiritual Exercises"),
    ("The Rule of Saint Benedict", "Rule of Saint Benedict"),
    ("Acts of the Apostles", "Acts of the Apostles"),
)


def safe_url(value):
    try:
        url = urlsplit(value)
        return url.scheme == "https" and bool(url.hostname)
    except (ValueError, TypeError, AttributeError):
        return False


def highlight_spans(text, terms=(), phrase=""):
    """Return offsets in the original text, using the search engine's word matching."""
    spans = list(engine.word_spans(text))
    words = [unicodedata.normalize("NFKC", text[start:end]).casefold() for start, end in spans]
    target = engine.tokens(phrase)
    if target:
        matches = []
        for index in range(len(words) - len(target) + 1):
            if words[index:index + len(target)] == target:
                start, end = spans[index][0], spans[index + len(target) - 1][1]
                if matches and start < matches[-1][1]:
                    matches[-1] = (matches[-1][0], end)
                else:
                    matches.append((start, end))
        return matches
    wanted = {word for term in terms for word in engine.tokens(term)}
    return [span for span, word in zip(spans, words) if word in wanted]


def archive_art(parent):
    """Draw a small book and rising sun using only Tk's canvas."""
    canvas = tk.Canvas(parent, width=170, height=92, bg=BG, highlightthickness=0)
    canvas.create_oval(71, 11, 99, 39, outline=GOLD, width=2)
    for x1, y1, x2, y2 in ((85, 2, 85, 6), (64, 8, 68, 12), (102, 12, 106, 8),
                           (57, 25, 63, 25), (107, 25, 113, 25)):
        canvas.create_line(x1, y1, x2, y2, fill=GOLD, width=2)
    canvas.create_line(30, 48, 47, 43, 66, 44, 85, 51, 104, 44, 123, 43, 140, 48,
                       140, 76, 122, 72, 103, 73, 85, 81, 67, 73, 48, 72, 30, 76, 30, 48,
                       fill=ACCENT, width=2, smooth=True)
    canvas.create_line(85, 51, 85, 80, fill=ACCENT, width=2)
    for points in ((40, 53, 58, 51, 75, 56), (40, 62, 58, 60, 75, 65),
                   (95, 56, 112, 51, 130, 53), (95, 65, 112, 60, 130, 62)):
        canvas.create_line(*points, fill=MUTED, smooth=True)
    return canvas


def csv_cell(value):
    if isinstance(value, str) and (value.startswith(("\r", "\n", "\t")) or value.lstrip().startswith(("=", "+", "@", "-"))):
        return "'" + value
    return value


def sort_records(records, column, descending=False):
    """Sort displayed records while keeping missing values at the end."""
    def value(record):
        if column in {"year", "downloads"}:
            number = record.get(column)
            return number if type(number) is int else None
        text = (engine.SOURCES[record["source"]][0] if column == "source" else
                KINDS[record["kind"]] if column == "kind" else record.get(column))
        return unicodedata.normalize("NFKC", text).casefold() if isinstance(text, str) and text else None

    with_values, missing = [], []
    for record in records:
        key = value(record)
        (missing if key is None else with_values).append((key, record))
    with_values.sort(key=lambda item: item[0], reverse=descending)
    return [record for _, record in with_values + missing]


def write_results_csv(path, rows):
    """Replace the export only after all rows have been written successfully."""
    target = Path(path).resolve()
    fields = ("title", "source", "kind", "author", "year", "downloads", "excerpt", "url", "evidence_url",
              *engine.CREDIT_LABELS)
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else None
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", delete=False,
                                         dir=target.parent, prefix=".book_finder_", suffix=".tmp") as out:
            name = out.name
            writer = csv.writer(out)
            writer.writerow(fields)
            for record in rows:
                values = dict(record, **engine.record_credits(record),
                              source=engine.SOURCES[record["source"]][0], kind=KINDS[record["kind"]])
                writer.writerow(csv_cell(values.get(field)) for field in fields)
        if mode is not None:
            os.chmod(name, mode)
        os.replace(name, target)
    finally:
        if name is not None:
            try:
                os.unlink(name)
            except FileNotFoundError:
                pass


class ApiKeysWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.title("API keys")
        self.transient(app.root)
        self.app = app
        self.vars = {}
        self.entries = []
        self.get_key_buttons = {}
        self.paste_buttons = {}
        self.check_buttons = {}
        self.key_status = {}
        self.revisions = {}
        self.original_keys = {}
        self.check_token = object()
        panel = ttk.Frame(self, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="1. Get a key   2. Paste it   3. Check it (optional)   4. Save keys", wraplength=680).grid(
            row=0, column=0, columnspan=5, sticky="w", pady=(0, 10))
        for index, (source, (label, _)) in enumerate(api_keys.KEY_INFO.items()):
            line = 1 + index * 2
            ttk.Label(panel, text=label).grid(row=line, column=0, sticky="w", padx=(0, 8), pady=4)
            current = app.api_keys.get(source, "")
            self.vars[source] = tk.StringVar(value=current if isinstance(current, str) else "")
            self.original_keys[source] = self.vars[source].get().strip()
            self.revisions[source] = 0
            self.key_status[source] = tk.StringVar(value="Saved locally; not checked" if self.vars[source].get().strip() else "No key added")
            entry = ttk.Entry(panel, textvariable=self.vars[source], width=40, show="*")
            entry.grid(row=line, column=1, sticky="ew", pady=4)
            self.entries.append(entry)
            paste = ttk.Button(panel, text="Paste", command=lambda s=source: self.paste_key(s))
            paste.grid(row=line, column=2, padx=(8, 0))
            self.paste_buttons[source] = paste
            check = ttk.Button(panel, text="Check", command=lambda s=source: self.check_key(s))
            check.grid(row=line, column=3, padx=(8, 0))
            self.check_buttons[source] = check
            button = ttk.Button(panel, text="Get key", command=lambda s=source: self.open_registration(s))
            button.grid(row=line, column=4, padx=(8, 0))
            self.get_key_buttons[source] = button
            ttk.Label(panel, textvariable=self.key_status[source]).grid(row=line + 1, column=1, columnspan=4, sticky="w")
            self.vars[source].trace_add("write", lambda *_args, s=source: self.key_changed(s))
        panel.columnconfigure(1, weight=1)
        self.show_keys = tk.BooleanVar(value=False)
        bottom = 1 + 2 * len(api_keys.KEY_INFO)
        ttk.Checkbutton(panel, text="Show keys", variable=self.show_keys, command=self.toggle_visibility).grid(
            row=bottom, column=0, columnspan=5, sticky="w", pady=6)
        self.feedback = tk.StringVar(value="Keys are saved on this computer. Clear a field to remove a key.")
        ttk.Label(panel, textvariable=self.feedback, wraplength=680).grid(row=bottom + 1, column=0, columnspan=5, sticky="w")
        buttons = ttk.Frame(panel)
        buttons.grid(row=bottom + 2, column=0, columnspan=5, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(buttons, text="Save keys", command=self.save).pack(side="right", padx=6)

    def toggle_visibility(self):
        for entry in self.entries:
            entry.configure(show="" if self.show_keys.get() else "*")

    def open_registration(self, source):
        label, url = api_keys.KEY_INFO[source]
        try:
            opened = webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        self.feedback.set(f"Opened the {label} key page. Follow its instructions, then return here." if opened else
                          f"Could not open the browser. Visit {url}")

    def key_changed(self, source):
        self.revisions[source] += 1
        value = self.vars[source].get().strip()
        self.key_status[source].set("Ready to save; not checked" if value else "Empty; save to remove")

    def paste_key(self, source):
        try:
            value = self.clipboard_get().strip()
        except tk.TclError:
            self.feedback.set("Could not read the clipboard. Copy a key and try again.")
            return
        self.vars[source].set(value)
        self.feedback.set("Key pasted. Check it or save when ready.")

    def check_key(self, source):
        value = self.vars[source].get().strip()
        if not value or any(char.isspace() for char in value):
            self.key_status[source].set("Enter a key without spaces before checking.")
            return
        revision = self.revisions[source]
        self.key_status[source].set("Checking with the provider…")
        self.check_buttons[source].state(["disabled"])
        threading.Thread(target=self.check_in_background, args=(source, value, revision), daemon=True).start()

    def check_in_background(self, source, value, revision):
        try:
            engine.check_api_key(source, value)
            message = "Key accepted now. Save it to use this collection."
        except HTTPError as exc:
            code = exc.code
            exc.close()
            message = ("Key rejected or not authorized. Check it with the provider." if code in (401, 403) else
                       "Provider rate limit reached. Try checking again later." if code == 429 else
                       "Could not check the key. Try again later.")
        except Exception:
            message = "Could not check the key. Check your connection and try again."
        self.app.inbox.put(("key_check", self.check_token, source, revision, message))

    def finish_key_check(self, source, revision, message):
        self.check_buttons[source].state(["!disabled"])
        if revision == self.revisions[source]:
            self.key_status[source].set(message)

    def save(self):
        changes = {source: value.get().strip() for source, value in self.vars.items()
                   if value.get().strip() != self.original_keys[source]}
        if any(any(char.isspace() for char in value) for value in changes.values()):
            self.feedback.set("Keys were not saved. Remove spaces or line breaks, then try again.")
            messagebox.showerror("Could not save keys", "API keys cannot contain spaces or line breaks.", parent=self)
            return
        self.feedback.set("Saving keys…")
        self.update_idletasks()
        try:
            saved = api_keys.save_keys(self.app.keys_path, changes, expected=self.original_keys, fill_missing=True)
        except (OSError, ValueError) as exc:
            self.feedback.set("Keys were not saved. Check the file and try again.")
            messagebox.showerror("Could not save keys", f"Check the key file and its permissions, then try again.\n\n{exc}", parent=self)
            return
        self.app.update_api_keys(saved)
        self.app.status.set("API keys saved.")
        self.destroy()


class VerifyPassageWindow(tk.Toplevel):
    """Check a phrase against a snapshot of a selected Archive record."""

    def __init__(self, app, record):
        super().__init__(app.root)
        self.title("Verify a passage")
        self.transient(app.root)
        self.app, self.record = app, dict(record)
        self.token = object()
        self.evidence_url = ""
        self.verified = None
        panel = ttk.Frame(self, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=record["title"], wraplength=560, font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        ttk.Label(panel, text="Enter 2–24 words as they may appear in this scan's OCR.", wraplength=560).pack(anchor="w", pady=(8, 4))
        self.phrase = tk.StringVar(value=record.get("matched_phrase", "") if isinstance(record.get("matched_phrase"), str) else "")
        self.entry = ttk.Entry(panel, textvariable=self.phrase, width=65)
        self.entry.pack(fill="x")
        self.entry.bind("<Return>", lambda _: self.start())
        self.feedback = tk.StringVar(value="Check the wording in this selected Internet Archive record.")
        ttk.Label(panel, textvariable=self.feedback, wraplength=560).pack(anchor="w", pady=(8, 4))
        self.excerpt = app.textbox(panel, 6, 65, "disabled")
        self.excerpt.pack(fill="both", expand=True)
        self.excerpt.tag_configure("highlight", background=HIGHLIGHT, foreground=TEXT)
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x", pady=(10, 0))
        self.verify_button = ttk.Button(buttons, text="Verify passage", command=self.start)
        self.verify_button.pack(side="left")
        self.ocr_button = ttk.Button(buttons, text="Open OCR", command=self.open_ocr, state="disabled")
        self.ocr_button.pack(side="left", padx=6)
        self.save_button = ttk.Button(buttons, text="Save verified record", command=self.save_verified, state="disabled")
        self.save_button.pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(panel, text="Use this title in a new search", command=self.search_title).pack(anchor="w", pady=(6, 0))
        self.phrase.trace_add("write", self.phrase_changed)
        self.entry.focus_set()

    def phrase_changed(self, *_):
        self.evidence_url = ""
        self.verified = None
        self.ocr_button.state(["disabled"])
        self.save_button.state(["disabled"])
        self.set_excerpt("")
        self.feedback.set("Check the wording in this selected Internet Archive record.")

    def start(self):
        if self.verify_button.instate(["disabled"]):
            return
        phrase = self.phrase.get()
        try:
            engine.validate({"query": phrase, "mode": "exact", "sources": ["archive"]})
        except ValueError as exc:
            self.feedback.set(str(exc))
            return
        self.evidence_url = ""
        self.verified = None
        self.ocr_button.state(["disabled"])
        self.save_button.state(["disabled"])
        self.set_excerpt("")
        self.verify_button.state(["disabled"])
        self.entry.state(["disabled"])
        self.feedback.set("Checking this scan's public OCR…")
        threading.Thread(target=self.lookup, args=(phrase,), daemon=True).start()

    def lookup(self, phrase):
        try:
            result = engine.verify_archive_passage(self.record, phrase)
        except Exception:
            result = {"status": "unavailable", "excerpt": "", "evidence_url": ""}
        self.app.inbox.put(("verify_passage", self.token, phrase, result))

    def set_excerpt(self, value, phrase=""):
        self.excerpt.configure(state="normal")
        self.excerpt.delete("1.0", "end")
        offset = 0
        for start, end in highlight_spans(value, phrase=phrase):
            self.excerpt.insert("end", value[offset:start])
            self.excerpt.insert("end", value[start:end], ("highlight",))
            offset = end
        self.excerpt.insert("end", value[offset:])
        self.excerpt.configure(state="disabled")

    def finish(self, phrase, result):
        self.verify_button.state(["!disabled"])
        self.entry.state(["!disabled"])
        self.evidence_url = result.get("evidence_url", "")
        self.ocr_button.state(["!disabled"] if safe_url(self.evidence_url) else ["disabled"])
        status = result.get("status")
        if status == "found":
            self.feedback.set("Matching words found in the OCR. Check the scan for context and OCR errors.")
            self.set_excerpt(result["excerpt"], phrase)
            self.verified = {"kind": "exact", "excerpt": result["excerpt"], "matched_phrase": phrase.strip(),
                             "evidence_url": self.evidence_url, "terms": engine.keywords(phrase)}
            self.save_button.state(["!disabled"])
        elif status == "not_found":
            self.feedback.set("No matching passage found in a readable excerpt. OCR errors or formatting may hide words.")
        else:
            self.feedback.set("Public OCR is unavailable for this scan. Try again or inspect the record.")

    def save_verified(self):
        if self.verified is None:
            return
        try:
            research_store.update_saved(self.app.saved_path, self.record, evidence=self.verified)
        except (OSError, ValueError, TypeError) as exc:
            self.feedback.set("Could not save the verified record. Check the saved list and try again.")
            messagebox.showerror("Save failed", str(exc), parent=self)
            return
        self.app.saved = self.app.read_saved()
        self.app.render()
        self.feedback.set("Verified record saved. Check the original scan for context.")

    def search_title(self):
        self.app.load_research_example("topic", self.record["title"])
        self.app.choices["archive"].set(True)
        self.app.status.set("Title loaded. Edit it or search for related records.")
        self.destroy()

    def open_ocr(self):
        if not safe_url(self.evidence_url):
            return
        try:
            opened = webbrowser.open(self.evidence_url)
        except (OSError, webbrowser.Error):
            opened = False
        self.feedback.set("Opened the OCR in your browser." if opened else "Could not open the OCR in your browser.")


class App:
    def __init__(self, root, data_dir=DATA, run_search=engine.search):
        self.root, self.run_search = root, run_search
        self.saved_path = data_dir / "research_list.json"
        self.keys_path = data_dir / "api_keys.json"
        self.api_keys = {}
        self.key_window = None
        self.verify_window = None
        try:
            self.api_keys = api_keys.load_keys(self.keys_path)
        except (OSError, ValueError):
            pass
        root.title("Book & Archive Finder")
        root.geometry("1230x880")
        root.minsize(965, 815)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.inbox = queue.Queue()
        self.busy = False
        self.lookup_token = None
        self.active_lookups = 0
        self.partial_started = False
        self.continuation = None
        self.results, self.rows = [], []
        self.sort_column = None
        self.sort_descending = False
        self.saved_error = False
        self.saved = self.read_saved()
        self.mode = tk.StringVar(value="exact")
        self.language = tk.StringVar(value=engine.LANGUAGES["en"])
        self.translate = tk.BooleanVar(value=True)
        self.hint, self.lo = (tk.StringVar() for _ in range(2))
        self.hi = tk.StringVar(value="1899")
        self.journals_only = tk.BooleanVar()
        self.order = tk.StringVar(value=engine.ORDERS["evidence"])
        self.status = tk.StringVar(value="Ready.")
        self.summary = tk.StringVar()
        self.filter = tk.StringVar(value="All evidence")
        self.result_query = tk.StringVar()
        self.show_saved = tk.BooleanVar()
        self.choices = {
            key: tk.BooleanVar(value=collection.selected_by_default and (not collection.key_url or self.has_api_key(key)))
            for key, collection in COLLECTIONS.items()
        }
        self.report = ""
        self.results_report = ""
        self.freshness = tk.StringVar(value="")
        self.style()
        self.build()
        self.result_query.trace_add("write", lambda *_: self.render())
        self.update_mode()
        self.render()
        self.pending = root.after(80, self.poll)

    def style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, font=("TkDefaultFont", 10))
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("Panel.TLabel", background=PANEL)
        s.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
        families = {family.casefold(): family for family in tkfont.families(self.root)}
        forgetica = families.get("sans forgetica")
        header_font = (forgetica, 30) if forgetica else ("TkDefaultFont", 30, "bold")
        s.configure("Header.TLabel", font=header_font)
        s.configure("Index.TLabel", foreground=ACCENT, font=("TkFixedFont", 11, "bold"))
        s.configure("Section.TLabel", background=PANEL, foreground=ACCENT, font=("TkFixedFont", 11, "bold"))
        s.configure("Title.TLabel", background=PANEL, font=("TkDefaultFont", 16, "bold"))
        s.configure("TButton", background=BUTTON, bordercolor=BORDER, borderwidth=1, relief="flat", padding=(6, 6))
        s.map("TButton", background=[("disabled", BUTTON), ("pressed", "#b5d1be"), ("active", HOVER)],
              bordercolor=[("focus", ACCENT)], foreground=[("disabled", MUTED)])
        s.configure("Primary.TButton", background=ACCENT, foreground=FIELD, padding=(12, 8), font=("TkDefaultFont", 11, "bold"))
        s.map("Primary.TButton", background=[("disabled", BUTTON), ("pressed", "#10352f"), ("active", "#17483f")],
              bordercolor=[("focus", TEXT)],
              foreground=[("disabled", MUTED), ("!disabled", FIELD)])
        s.configure("TMenubutton", background=BUTTON, borderwidth=0, relief="flat", padding=(4, 6))
        s.map("TMenubutton", background=[("pressed", "#b5d1be"), ("active", HOVER), ("focus", HOVER)])
        s.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER, padding=4)
        s.map("TEntry", bordercolor=[("focus", ACCENT)])
        s.configure("TCombobox", fieldbackground=FIELD, background=BUTTON, foreground=TEXT,
                    bordercolor=BORDER, arrowcolor=TEXT, padding=3)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
              background=[("disabled", BUTTON), ("pressed", "#b5d1be"), ("active", HOVER)],
              bordercolor=[("focus", ACCENT)])
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SELECTED)
        self.root.option_add("*TCombobox*Listbox.selectForeground", FIELD)
        for widget in ("TRadiobutton", "TCheckbutton"):
            s.configure(widget, background=PANEL, padding=3)
            s.map(widget, background=[("pressed", HOVER), ("active", BUTTON), ("focus", BUTTON)],
                  foreground=[("disabled", MUTED)])
        s.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                    font=("TkDefaultFont", 11), rowheight=32, borderwidth=0)
        s.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", FIELD)])
        s.configure("Treeview.Heading", background=BUTTON, foreground=TEXT, padding=6, borderwidth=0, relief="flat")
        s.map("Treeview.Heading", background=[("active", HOVER)])
        s.configure("Vertical.TScrollbar", background=BORDER, troughcolor=PANEL, bordercolor=PANEL,
                    arrowcolor=FIELD, lightcolor=BORDER, darkcolor=BORDER)
        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD)

    def label(self, parent, text, style="Panel.TLabel"):
        ttk.Label(parent, text=text, style=style).pack(anchor="w")

    def textbox(self, parent, height, width, state="normal"):
        return tk.Text(parent, height=height, width=width, wrap="word", bg=FIELD, fg=TEXT,
                       insertbackground=TEXT, padx=8, pady=5, state=state, relief="flat",
                       highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
                       selectbackground=SELECTED, selectforeground=FIELD,
                       font=("TkDefaultFont", 10))

    def build(self):
        top = ttk.Frame(self.root, padding=(24, 14, 24, 12))
        top.pack(fill="x")
        archive_art(top).pack(side="right", padx=(12, 0))
        heading = ttk.Frame(top)
        heading.pack(side="left", fill="x", expand=True)
        self.label(heading, "RESEARCH DESK    /    PUBLIC COLLECTIONS", "Index.TLabel")
        self.label(heading, "Book & Archive Finder", "Header.TLabel")
        self.label(heading, "Trace a passage. Find related works. Inspect the evidence.", "TLabel")
        body = ttk.Panedwindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        search_panel = ttk.Frame(body, style="Panel.TFrame")
        right = ttk.Frame(body, style="Panel.TFrame", padding=13)
        body.add(search_panel, weight=0)
        body.add(right, weight=1)
        self.verify_button = ttk.Button(right, text="Verify a passage in this Archive record…",
                                        command=self.open_verifier, state="disabled")
        self.verify_button.pack(side="bottom", anchor="w", pady=(5, 0))
        more_actions = ttk.Frame(right, style="Panel.TFrame")
        more_actions.pack(side="bottom", fill="x", pady=(4, 0))
        actions = ttk.Frame(right, style="Panel.TFrame")
        actions.pack(side="bottom", fill="x")
        self.buttons = {}
        for key, label, action in (("url", "Open record", lambda: self.open_link("url")),
                                   ("copy", "Copy link", self.copy_link),
                                   ("evidence_url", "Open OCR", lambda: self.open_link("evidence_url")),
                                   ("similar", "Find related", self.related),
                                   ("saved", "Save record", self.toggle_save)):
            parent = more_actions if key in {"similar", "saved"} else actions
            self.buttons[key] = ttk.Button(parent, text=label, command=action, state="disabled")
            self.buttons[key].pack(side="left", padx=(0, 4))
        self.search_panel = search_panel
        scroll_area = ttk.Frame(search_panel, style="Panel.TFrame")
        scroll_area.pack(fill="both", expand=True)
        search_actions = ttk.Frame(search_panel, style="Panel.TFrame", padding=(13, 4, 13, 10))
        search_actions.pack(side="bottom", fill="x")
        ttk.Button(search_actions, text="API keys…", command=self.open_api_keys).pack(side="right", padx=(6, 0))
        self.search_button = ttk.Button(search_actions, text="Search collections", style="Primary.TButton",
                                        command=self.start)
        self.search_button.pack(side="left", fill="x", expand=True)
        self.search_canvas = tk.Canvas(scroll_area, width=320, bg=PANEL, highlightthickness=0)
        scrollbar = ttk.Scrollbar(scroll_area, orient="vertical", command=self.search_canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.search_canvas.pack(side="left", fill="both", expand=True)
        self.search_canvas.configure(yscrollcommand=scrollbar.set)
        left = ttk.Frame(self.search_canvas, style="Panel.TFrame", padding=13)
        window = self.search_canvas.create_window(0, 0, window=left, anchor="nw")
        left.bind("<Configure>", lambda _: self.search_canvas.configure(scrollregion=self.search_canvas.bbox("all")))
        self.search_canvas.bind("<Configure>", lambda event: self.search_canvas.itemconfigure(window, width=event.width))
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(event, self.scroll_search_panel, add="+")
        self.label(left, "01 / SEARCH", "Section.TLabel")
        for key, (label, _, _) in MODES.items():
            ttk.Radiobutton(left, text=label, variable=self.mode, value=key, command=self.update_mode).pack(anchor="w")
        self.instructions = ttk.Label(left, style="Muted.TLabel", wraplength=282)
        self.instructions.pack(anchor="w", pady=(2, 5))
        self.text = self.textbox(left, 4, 29)
        self.text.pack(fill="x")
        self.text.bind("<Control-Return>", self.search_shortcut)
        examples = ttk.Frame(left, style="Panel.TFrame")
        examples.pack(fill="x", pady=4)
        ttk.Button(examples, text="Load example", command=self.load_example).pack(anchor="w")
        question_button = ttk.Menubutton(examples, text="Questions & sources")
        question_button.pack(anchor="w", pady=(4, 0))
        self.questions_menu = tk.Menu(question_button, tearoff=False)
        for question in QUESTIONS_TO_EXPLORE:
            self.questions_menu.add_command(label=question, command=lambda q=question: self.load_research_example("exact", q))
        self.questions_menu.add_separator()
        for label, topic in SOURCES_TO_EXPLORE:
            self.questions_menu.add_command(label="Find works: " + label,
                                            command=lambda q=topic: self.load_research_example("topic", q))
        question_button.configure(menu=self.questions_menu)
        self.label(left, "Title or topic hint (optional)")
        self.hint_entry = ttk.Entry(left, textvariable=self.hint)
        self.hint_entry.pack(fill="x", pady=(2, 5))
        years = ttk.Frame(left, style="Panel.TFrame")
        years.pack(fill="x")
        for label, variable in (("From year", self.lo), ("To year", self.hi)):
            cell = ttk.Frame(years, style="Panel.TFrame")
            cell.pack(side="left", fill="x", expand=True, padx=(0, 5))
            self.label(cell, label)
            ttk.Entry(cell, textvariable=variable, width=8).pack(fill="x", pady=2)
        ttk.Label(left, text="Filters record dates, which can differ from dates mentioned in the text.",
                  style="Muted.TLabel", wraplength=282).pack(anchor="w", pady=(0, 5))
        self.label(left, "Search language")
        languages = ttk.Combobox(left, state="readonly", textvariable=self.language,
                                 values=list(engine.LANGUAGES.values()), width=16)
        languages.pack(fill="x", pady=(2, 0))
        languages.bind("<<ComboboxSelected>>", lambda _: self.update_mode())
        self.translate_control = ttk.Checkbutton(left, text="Translate English via MyMemory", variable=self.translate)
        self.translate_control.pack(anchor="w", pady=(0, 4))
        ttk.Combobox(left, state="readonly", textvariable=self.order,
                     values=list(engine.ORDERS.values()), width=18).pack(fill="x", pady=(0, 4))
        self.label(left, "COLLECTIONS", "Section.TLabel")
        collection_actions = ttk.Frame(left, style="Panel.TFrame")
        collection_actions.pack(fill="x", pady=(2, 4))
        ttk.Button(collection_actions, text="Select available", command=lambda: self.select_collections(True)).pack(side="left")
        ttk.Button(collection_actions, text="Clear available", command=lambda: self.select_collections(False)).pack(side="left", padx=(6, 0))
        self.checks = {}
        for key, (label, _) in engine.SOURCES.items():
            self.checks[key] = ttk.Checkbutton(left, text=label, variable=self.choices[key])
            self.checks[key].pack(anchor="w")
        ttk.Checkbutton(left, text="Archive journals only",
                        variable=self.journals_only).pack(anchor="w")

        self.label(right, "02 / EVIDENCE", "Section.TLabel")
        ttk.Label(right, textvariable=self.summary, style="Title.TLabel").pack(anchor="w", pady=(4, 6))
        controls = ttk.Frame(right, style="Panel.TFrame")
        controls.pack(fill="x", pady=(0, 6))
        cmb = ttk.Combobox(controls, state="readonly", textvariable=self.filter, width=16,
                           values=("All evidence", *KINDS.values()))
        cmb.pack(side="left")
        cmb.bind("<<ComboboxSelected>>", lambda _: self.render())
        ttk.Checkbutton(controls, text="Saved list", variable=self.show_saved, command=self.render).pack(side="left", padx=8)
        ttk.Button(controls, text="Export CSV", command=self.export_csv).pack(side="right")
        batch_actions = ttk.Frame(right, style="Panel.TFrame")
        batch_actions.pack(fill="x", pady=(0, 6))
        self.next_button = ttk.Button(batch_actions, text="Scan next Archive batch", command=self.next_archive, state="disabled")
        self.next_button.pack(side="left")
        self.explore_button = ttk.Button(batch_actions, text="Explore random batch", command=self.explore_archive, state="disabled")
        self.explore_button.pack(side="left", padx=(6, 0))
        filter_row = ttk.Frame(right, style="Panel.TFrame")
        filter_row.pack(fill="x", pady=(0, 6))
        ttk.Label(filter_row, text="Filter loaded records:", style="Panel.TLabel").pack(side="left", padx=(0, 6))
        ttk.Button(filter_row, text="Clear", command=lambda: self.result_query.set("")).pack(side="right", padx=(6, 0))
        self.filter_entry = ttk.Entry(filter_row, textvariable=self.result_query)
        self.filter_entry.pack(side="left", fill="x", expand=True)
        self.filter_entry.bind("<Escape>", self.clear_filter)
        self.root.bind("<Control-f>", self.focus_filter)
        grid = ttk.Frame(right, style="Panel.TFrame")
        grid.pack(fill="both", expand=True)
        self.table = ttk.Treeview(grid, columns=("title", "source", "kind", "year", "downloads"), show="headings",
                                  height=4, selectmode="browse")
        for key, label, width, minimum in (("title", "Title", 100, 100), ("source", "Collection", 160, 160),
                                           ("kind", "Evidence", 125, 125), ("year", "Year", 50, 50),
                                           ("downloads", "Downloads", 95, 95)):
            self.table.heading(key, text=label, anchor="w", command=lambda column=key: self.sort_by(column))
            self.table.column(key, width=width, minwidth=minimum, stretch=key == "title")
        self.table.tag_configure("alternate", background=ALTERNATE)
        self.table.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(grid, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.bind("<<TreeviewSelect>>", lambda _: self.show_details())
        self.table.bind("<Double-1>", lambda _: self.open_link("url"))
        self.table.bind("<Return>", lambda _: self.open_link("url"))
        ttk.Label(right, text="Click a column to sort · Ctrl+F filters · Enter opens a selected record",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 0))
        self.label(right, "MATCH DETAILS", "Section.TLabel")
        details_frame = ttk.Frame(right, style="Panel.TFrame")
        details_frame.pack(fill="both", expand=True, pady=3)
        self.details = self.textbox(details_frame, 4, 1, "disabled")
        self.details.configure(font=("TkDefaultFont", 11), spacing1=2)
        self.details.tag_configure("record_title", font=("TkDefaultFont", 12, "bold"), spacing3=4)
        self.details.tag_configure("highlight", background=HIGHLIGHT, foreground=TEXT)
        self.details.tag_raise("sel")
        self.details.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(details_frame, command=self.details.yview)
        scroll.pack(side="right", fill="y")
        self.details.configure(yscrollcommand=scroll.set)
        footer = ttk.Frame(self.root, padding=(24, 0, 24, 10))
        footer.pack(fill="x")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=88)
        self.progress.pack(side="right", padx=(8, 0))
        self.cancel_button = ttk.Button(footer, text="Cancel search", command=self.cancel_lookup, state="disabled")
        self.cancel_button.pack(side="right", padx=(8, 0))
        ttk.Label(footer, textvariable=self.freshness).pack(side="right", padx=(8, 0))
        ttk.Label(footer, textvariable=self.status, wraplength=760).pack(side="left", fill="x", expand=True)

    def scroll_search_panel(self, event):
        """Scroll only when the pointer is over the search panel."""
        widget = event.widget
        if isinstance(widget, (tk.Text, ttk.Combobox)):
            return
        while widget is not None and widget is not self.search_panel:
            widget = widget.master
        if widget is None:
            return
        direction = -1 if event.num == 4 or event.delta > 0 else 1
        self.search_canvas.yview_scroll(direction, "units")
        return "break"

    def update_mode(self):
        mode = self.mode.get()
        self.instructions.configure(text=MODES[mode][1])
        self.hint_entry.state(["disabled"] if mode == "topic" else ["!disabled"])
        self.translate_control.state(["disabled"] if self.language.get() == "English" else ["!disabled"])
        for key, widget in self.checks.items():
            missing = key in api_keys.KEY_INFO and not self.has_api_key(key)
            widget.configure(text=engine.SOURCES[key][0] + (" (add API key)" if missing else ""))
            disabled = missing or (mode == "exact" and key not in engine.TEXT_SOURCES)
            widget.state(["disabled"] if disabled else ["!disabled"])

    def select_collections(self, selected):
        """Change only collections usable in the current mode and with available keys."""
        for key, widget in self.checks.items():
            if not widget.instate(["disabled"]):
                self.choices[key].set(selected)

    def focus_filter(self, _event):
        self.filter_entry.focus_set()
        self.filter_entry.selection_range(0, "end")
        return "break"

    def clear_filter(self, _event):
        self.result_query.set("")
        return "break"

    def sort_by(self, column):
        if self.sort_column != column:
            self.sort_column, self.sort_descending = column, False
        elif not self.sort_descending:
            self.sort_descending = True
        else:
            self.sort_column, self.sort_descending = None, False
        for key, label in RESULT_COLUMNS.items():
            indicator = (" ▼" if self.sort_descending else " ▲") if key == self.sort_column else ""
            self.table.heading(key, text=label + indicator)
        self.render()

    def has_api_key(self, source):
        value = self.api_keys.get(source, "")
        return isinstance(value, str) and bool(value.strip())

    def open_api_keys(self):
        if self.key_window is not None and self.key_window.winfo_exists():
            self.key_window.lift()
            return
        try:
            saved = api_keys.load_keys(self.keys_path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not read API keys", f"{exc}\nFile: {self.keys_path}", parent=self.root)
            return
        self.update_api_keys(saved)
        self.key_window = ApiKeysWindow(self)

    def update_api_keys(self, saved):
        previous = {source: self.has_api_key(source) for source in api_keys.KEY_INFO}
        self.api_keys = saved
        for source in api_keys.KEY_INFO:
            available = self.has_api_key(source)
            if available != previous[source]:
                self.choices[source].set(available)
        self.update_mode()

    def load_example(self):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", MODES[self.mode.get()][2])
        self.hint.set("A Tale of Two Cities" if self.mode.get() == "exact" else "")
        if self.mode.get() == "exact":
            self.choices["wikisource"].set(True)
        self.status.set("Example loaded. Edit it or search the collections.")

    def load_research_example(self, mode, text):
        """Prepare an editable search without changing collection settings."""
        self.mode.set(mode)
        self.update_mode()
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.hint.set("")
        self.status.set("Example loaded. Edit the wording or start a search.")

    def search_shortcut(self, _event):
        self.start()
        return "break"

    def start(self):
        if self.busy:
            return
        mode = self.mode.get()
        try:
            language = next(key for key, label in engine.LANGUAGES.items() if label == self.language.get())
            order = next(key for key, label in engine.ORDERS.items() if label == self.order.get())
            payload = dict(mode=mode, language=language, order=order, journals_only=self.journals_only.get(),
                           translate=self.translate.get() and language != "en",
                           query=self.text.get("1.0", "end-1c"),
                           hint="" if mode == "topic" else self.hint.get(),
                           sources=[key for key, var in self.choices.items() if var.get()
                                    and (mode != "exact" or key in engine.TEXT_SOURCES)],
                           from_year=int(self.lo.get()) if self.lo.get().strip() else None,
                           to_year=int(self.hi.get()) if self.hi.get().strip() else None)
        except ValueError:
            self.status.set("Enter whole years, or leave either year blank.")
            return
        try:
            engine.validate(payload)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.run_lookup(self.run_search, payload, append=False)

    def next_archive(self):
        if not self.busy and self.continuation and not self.show_saved.get():
            self.run_lookup(engine.continue_archive, self.continuation, append=True)

    def explore_archive(self):
        if not self.busy and self.continuation and not self.show_saved.get():
            self.run_lookup(engine.continue_archive, self.continuation, append=True, explore=True)

    def run_lookup(self, action, payload, append, explore=False):
        if self.active_lookups >= 2:
            self.status.set("Waiting for earlier collection requests to finish. Try again shortly.")
            return
        self.busy = True
        self.partial_started = False
        self.lookup_token = object()
        self.active_lookups += 1
        message = ("Choosing and scanning an unchecked Archive batch…" if explore else
                   "Scanning the next Internet Archive batch…" if append else "Searching selected collections…")
        self.status.set(message + (" Previous results remain available." if self.results else ""))
        self.next_button.state(["disabled"])
        self.explore_button.state(["disabled"])
        self.search_button.state(["disabled"])
        self.cancel_button.state(["!disabled"])
        if not append and action is engine.search:
            self.progress.configure(mode="determinate", maximum=100, value=0)
        else:
            self.progress.configure(mode="indeterminate", value=0)
            self.progress.start()
        if not self.rows:
            self.show_details()
        threading.Thread(target=self.lookup, args=(action, payload, append, dict(self.api_keys), explore, self.lookup_token), daemon=True).start()

    def cancel_lookup(self):
        if not self.busy:
            return
        self.lookup_token = None
        self.busy = False
        self.search_button.state(["!disabled"])
        self.cancel_button.state(["disabled"])
        self.progress.stop()
        self.progress.configure(value=0)
        self.status.set("Search canceled. Collection requests may finish in the background.")
        self.update_next_button()

    def lookup(self, action, payload, append, keys, explore, token):
        try:
            if append:
                result = action(payload, explore=True) if explore else action(payload)
            elif action is engine.search:
                result = action(payload, api_keys=keys,
                                on_progress=lambda done, total: self.inbox.put(("progress", token, done, total)),
                                on_partial=lambda data: self.inbox.put(("partial", token, data)))
            else:
                result = action(payload, api_keys=keys)
            self.inbox.put(("done", token, result, None, append))
        except ValueError as exc:
            self.inbox.put(("done", token, None, str(exc), append))
        except Exception:
            self.inbox.put(("done", token, None, "Search could not finish. Check your connection and try again.", append))

    def batch_report(self, data):
        report = "\n".join(f"{engine.SOURCES[s['id']][0]}: " +
                           (f"{s['count']} returned. " if s["status"] == "ok" else "Unavailable. ") + s["note"]
                           for s in data["sources"])
        if data.get("translated_query"):
            report = f"Searched in {engine.LANGUAGES[data['language']]}: {data['translated_query']}\n\n" + report
        return report

    def poll(self):
        while True:
            try:
                event = self.inbox.get_nowait()
            except queue.Empty:
                break
            if event[0] == "key_check":
                _, token, source, revision, message = event
                window = self.key_window
                if window is not None and window.check_token is token and window.winfo_exists():
                    window.finish_key_check(source, revision, message)
                continue
            if event[0] == "verify_passage":
                _, token, phrase, result = event
                window = self.verify_window
                if window is not None and window.token is token and window.winfo_exists():
                    window.finish(phrase, result)
                continue
            if event[0] == "progress":
                _, token, done, total = event
                if token is not self.lookup_token:
                    continue
                self.progress.configure(value=100 * done / total)
                self.status.set(f"Checked {done} of {total} collections…")
                continue
            if event[0] == "partial":
                _, token, data = event
                if token is not self.lookup_token:
                    continue
                if not self.partial_started:
                    self.filter.set("All evidence")
                    self.result_query.set("")
                    self.show_saved.set(False)
                    self.partial_started = True
                self.results = data["results"]
                self.continuation = data.get("continuation")
                self.results_report = self.batch_report(data)
                self.report = self.results_report
                self.render()
                continue
            _, token, data, error, append = event
            self.active_lookups -= 1
            if token is not self.lookup_token:
                continue
            self.lookup_token = None
            self.busy = False
            self.search_button.state(["!disabled"])
            self.cancel_button.state(["disabled"])
            self.progress.stop()
            self.progress.configure(value=0)
            if error:
                self.status.set(error)
                if not self.rows:
                    self.show_details()
            else:
                batch_report = self.batch_report(data)
                failed = sum(s["status"] != "ok" for s in data["sources"])
                if data["sources"] and failed == len(data["sources"]):
                    self.report = "Latest attempt: no collections responded.\n" + batch_report + (
                        "\n\nPrevious search report\n" + self.results_report if self.results_report else "")
                    if self.show_saved.get():
                        self.status.set("No collections responded. Turn off Saved list to see the report; try again.")
                    else:
                        self.status.set("No collections responded. Check the report and try again." +
                                        (" Previous results are still shown." if self.results else ""))
                    self.render()
                    self.update_next_button()
                    continue
                old = {r["id"]: r for r in self.results} if append else {}
                for record in data["results"]:
                    previous = old.get(record["id"])
                    if previous is None or (engine.weight(record), len(record["terms"])) > (
                        engine.weight(previous), len(previous["terms"])
                    ):
                        old[record["id"]] = record
                self.results = engine.order_results(old.values(), data.get("order", "evidence"))
                self.continuation = data.get("continuation")
                self.show_saved.set(False)
                if not append and not self.partial_started:
                    self.filter.set("All evidence")
                    self.result_query.set("")
                self.results_report = self.results_report + "\n" + batch_report if append else batch_report
                self.report = self.results_report
                self.freshness.set(("Last batch finished " if append else "Search finished ") +
                                   datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"))
                self.status.set(f"{len(self.results)} unique results • Archive batch complete" if append else
                                f"{len(self.results)} results   •   {len(data['sources']) - failed}/{len(data['sources'])} collections responded")
                self.render()
            self.update_next_button()
        self.pending = self.root.after(40, self.poll)

    def update_next_button(self):
        available = self.continuation and not self.busy and not self.show_saved.get()
        self.next_button.state(["!disabled"] if available else ["disabled"])
        self.explore_button.state(["!disabled"] if available else ["disabled"])

    def render(self):
        self.update_next_button()
        selected = self.selection()
        selected_id = selected["id"] if selected else None
        which = self.filter.get()
        src = self.saved if self.show_saved.get() else self.results
        query = unicodedata.normalize("NFKC", self.result_query.get().strip()).casefold()
        self.rows = []
        for record in src:
            if which != "All evidence" and KINDS[record["kind"]] != which:
                continue
            fields = (record["title"], *engine.record_credits(record).values(), engine.SOURCES[record["source"]][0],
                      record["excerpt"], str(record["year"]) if record["year"] is not None else "")
            if not query or any(query in unicodedata.normalize("NFKC", value).casefold() for value in fields):
                self.rows.append(record)
        if self.sort_column:
            self.rows = sort_records(self.rows, self.sort_column, self.sort_descending)
        self.table.delete(*self.table.get_children())
        for index, r in enumerate(self.rows):
            year = r["year"] if r["year"] is not None else "—"
            count = r.get("downloads")
            self.table.insert("", "end", iid=str(index),
                              values=(r["title"], engine.SOURCES[r["source"]][0], KINDS[r["kind"]],
                                      year, count if count is not None else "—"),
                              tags=("alternate",) if index % 2 else ())
            if r["id"] == selected_id:
                self.table.selection_set(str(index))
        title = "Saved records" if self.show_saved.get() else "Results"
        self.summary.set(f"{title}  /  {len(self.rows)}" if self.report or self.show_saved.get() else "No search run yet")
        self.show_details()

    def set_details(self, text, title=False, highlights=()):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        offset = 0
        for start, end in highlights:
            self.details.insert("end", text[offset:start])
            self.details.insert("end", text[start:end], ("highlight",))
            offset = end
        self.details.insert("end", text[offset:])
        if title:
            self.details.tag_add("record_title", "1.0", "1.end")
        self.details.configure(state="disabled")

    def selection(self):
        ids = self.table.selection()
        return self.rows[int(ids[0])] if ids else None

    def show_details(self):
        r = self.selection()
        self.verify_button.state(["!disabled"] if r and r.get("source") == "archive" else ["disabled"])
        for key, button in self.buttons.items():
            link_field = "url" if key == "copy" else key
            enabled = r and (safe_url(r.get(link_field, "")) if link_field in {"url", "evidence_url"} else True)
            button.state(["!disabled"] if enabled else ["disabled"])
        report = "\n\nCollection report\n" + self.report if self.report and not self.show_saved.get() else ""
        if not r:
            if self.rows:
                message = "Select a record to inspect its evidence."
            elif self.show_saved.get() and self.saved_error:
                message = "Saved records could not be read. Check or restore the saved records file, then restart."
            elif self.show_saved.get() and not self.saved:
                message = "No saved records yet. Select a result and choose Save record."
            elif self.result_query.get().strip() or self.filter.get() != "All evidence":
                message = "No records match these filters. Clear the filter or choose All evidence."
            elif self.show_saved.get():
                message = "No saved records to show. Select a result and choose Save record."
            elif self.busy:
                message = "Searching collections. Results and the collection report will appear here."
            elif self.report:
                message = "No results to show. Check the collection report or try broader words or dates."
            else:
                message = "Search public collections. Enter a passage or topic, then choose Search collections."
            self.set_details(message + report)
            return
        self.buttons["saved"].configure(text="Remove saved" if any(r["id"] == old["id"] for old in self.saved) else "Save record")
        detail = f"{r['title']}\n{KINDS[r['kind']]} • {engine.SOURCES[r['source']][0]}"
        highlights = highlight_spans(r["title"], r["terms"])
        if r.get("language") in engine.LANGUAGES:
            detail += " • " + engine.LANGUAGES[r["language"]]
        if r["kind"] == "translated":
            detail += "\nThe translated phrase was found. It does not establish the original English wording."
        if r["kind"] in {"exact", "translated"}:
            detail += "\nMatching ignores case, punctuation and spacing. Verify the text against the source."
        elif r["kind"] == "text":
            detail += "\nRelated excerpt: search terms overlap, but the context may differ."
        elif r["kind"] == "catalog":
            detail += "\nThis is a catalog lead. Its document text was not confirmed."
        if r["excerpt"]:
            detail += "\n"
            phrase = r.get("matched_phrase", "")
            phrase = phrase if isinstance(phrase, str) else ""
            matches = highlight_spans(r["excerpt"], r["terms"], phrase)
            highlights.extend((len(detail) + start, len(detail) + end) for start, end in matches)
            detail += r["excerpt"]
        credits = engine.record_credits(r)
        if credits["author"]:
            detail += f"\nAuthor: {credits['author']}"
        for field, label in engine.CREDIT_LABELS.items():
            if credits[field]:
                detail += f"\n{label}: {credits[field]}"
        if r.get("downloads") is not None:
            detail += f"\n{r['downloads']} Internet Archive downloads (not a reader count)"
        if r["terms"]:
            detail += "\n\nMatched terms: " + ", ".join(r["terms"])
        passages = r.get("verified_passages", [])
        if self.show_saved.get() and isinstance(passages, list):
            older = [p for p in passages if isinstance(p, dict) and
                     all(isinstance(p.get(k), str) and p[k] for k in ("matched_phrase", "excerpt", "evidence_url")) and
                     (p["matched_phrase"], p["excerpt"], p["evidence_url"]) !=
                     (r.get("matched_phrase"), r.get("excerpt"), r.get("evidence_url"))]
            if older:
                detail += "\n\nEarlier verified passages:"
                for passage in older:
                    detail += f"\n\n{passage['matched_phrase']}\n{passage['excerpt']}\nOCR: {passage['evidence_url']}"
        self.set_details(detail + report, title=True, highlights=highlights)

    def open_verifier(self):
        record = self.selection()
        if not record or record.get("source") != "archive":
            return
        if self.verify_window is not None and self.verify_window.winfo_exists():
            self.verify_window.lift()
            return
        self.verify_window = VerifyPassageWindow(self, record)

    def open_link(self, field):
        r = self.selection()
        if r and safe_url(r.get(field, "")):
            self.status.set("Opening the link in your browser…")
            self.root.update_idletasks()
            try:
                opened = webbrowser.open(r[field])
            except (OSError, webbrowser.Error):
                opened = False
            self.status.set("Opened the link in your browser." if opened else
                            "Could not open the link. Copy it and open it in your browser.")

    def copy_link(self):
        record = self.selection()
        if not record or not safe_url(record.get("url", "")):
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(record["url"])
        except tk.TclError:
            self.status.set("Could not copy the link.")
            return
        self.status.set("Record link copied.")

    def related(self):
        r = self.selection()
        if not r or self.busy:
            return
        self.mode.set("related")
        if r.get("language") in engine.LANGUAGES:
            self.language.set(engine.LANGUAGES[r["language"]])
            self.translate.set(False)
        self.update_mode()
        self.text.delete("1.0", "end")
        credits = engine.record_credits(r)
        description = " ".join(part for part in (r["title"], credits["author"], credits["creators"],
                                                   credits["contributors"], credits["associated_names"]) if part)
        if r["kind"] != "catalog" and r["excerpt"]:
            description = r["excerpt"]
        self.text.insert("1.0", description)
        self.hint.set("")
        self.start()

    def read_saved_file(self):
        return research_store.read_saved(self.saved_path)

    def read_saved(self):
        try:
            data = self.read_saved_file()
        except (OSError, ValueError):
            self.saved_error = True
            return []
        self.saved_error = False
        strings = ("id", "title", "source", "kind", "author", "excerpt", "url")
        return [r for r in data if isinstance(r, dict) and all(isinstance(r.get(k), str) for k in strings)
                and r["source"] in engine.SOURCES and r["kind"] in KINDS and "year" in r
                and isinstance(r.get("terms"), list) and all(isinstance(t, str) for t in r["terms"])]

    def toggle_save(self):
        r = self.selection()
        if not r:
            return
        removing = any(old["id"] == r["id"] for old in self.saved)
        self.status.set("Saving changes to your list…")
        self.root.update_idletasks()
        try:
            changed = research_store.update_saved(self.saved_path, r, remove=removing)
        except research_store.SavedListBusy as exc:
            self.status.set(str(exc))
            messagebox.showerror("Save failed", str(exc))
            return
        except research_store.InvalidSavedList:
            self.status.set("Could not update saved records. Check the file and try again.")
            messagebox.showerror("Save failed", f"Could not read saved records. No changes were made. Restore or repair the file, then try again.\nFile: {self.saved_path}")
            return
        except (OSError, ValueError, TypeError) as exc:
            self.status.set("Could not update saved records. Check file permissions and try again.")
            messagebox.showerror("Save failed", f"Check the file location and permissions, then try again.\n\n{exc}")
            return
        self.saved = self.read_saved()
        if self.saved_error:
            self.status.set("Changes saved, but the list could not be reloaded. Check the file.")
        elif removing:
            self.status.set("Removed from saved list." if changed else "Already removed from saved list.")
        else:
            self.status.set("Added to saved list." if changed else "Already in saved list.")
        if self.show_saved.get():
            self.render()
        else:
            self.show_details()

    def export_csv(self):
        if not self.rows:
            self.status.set("There are no displayed records to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV file", "*.csv")])
        if not path:
            self.status.set("Export canceled.")
            return
        self.status.set(f"Exporting {len(self.rows)} records…")
        self.root.update_idletasks()
        try:
            write_results_csv(path, self.rows)
        except (OSError, UnicodeError, csv.Error) as exc:
            self.status.set("Export failed. Choose a writable location and try again.")
            messagebox.showerror("Export failed", f"Choose a writable location and try again.\n\n{exc}")
            return
        self.status.set(f"Exported {len(self.rows)} records.")

    def close(self):
        self.root.after_cancel(self.pending)
        self.root.destroy()


def main():
    if sys.argv[1:] == ["--self-test"]:
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            root.withdraw()
            finder = App(root, data_dir=Path(directory))
            record = engine.row("wellcome", "test", "Test record", "https://example.org/test")
            research_store.update_saved(finder.saved_path, record)
            if research_store.read_saved(finder.saved_path) != [record]:
                raise RuntimeError("Saved-record self-test failed")
            root.update()
            finder.close()
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
