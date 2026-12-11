"""
Book & Archive Event Finder (v7) - free, no AI, no Claude key needed

Three ways to search:
  1. Search a topic      type an event, person, place or idea
  2. Find books like a   paste a passage you've read; the program finds books
     passage             about the same events, people and places
  3. Batch list          run a .txt or .csv list of topics

What's new in v7:
  * Passage analysis finds named phrases ("Great Fire of London"), key words
    and years mentioned in the text, then builds searches from them.
  * Relevance score: hits from several searches plus how many key terms
    appear in each title and author.
  * Thoroughness setting (Quick / Normal / Thorough).
  * "Use years from passage" sets the year range from dates in your text.
  * Results are cached for an hour, so repeat searches are faster.
  * Search history in the topic box.
  * My list: save interesting results and view them later.

Requires book_event_finder_v5.py and book_event_finder_v4.py in the same folder.
Run:  python book_event_finder_v7.py
"""

import csv
import queue
import re
import threading
import time
import urllib.parse
import webbrowser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import book_event_finder_v5 as v5

finder = v5.finder  # shared sources, keys and helpers

HISTORY_LIMIT = 20
CACHE_SECONDS = 3600
THOROUGHNESS = [("Quick", 3), ("Normal", 5), ("Thorough", 8)]
YEAR_PRESETS = [
    ("Any time", (-9999, 9999)),
    ("Before 1700", (0, 1699)),
    ("1450 to 1800", (1450, 1800)),
    ("1700 to 1900", (1700, 1900)),
    ("1900 to 1950", (1900, 1950)),
    ("Custom", None),
]
SORT_PRESETS = ["Best match first", "Oldest first", "Newest first", "Least read first", "Original order"]
PRESET_SORTS = {
    "Best match first": ("rank", True),
    "Oldest first": ("year", False),
    "Newest first": ("year", True),
    "Least read first": ("readers", False),
    "Original order": (None, False),
}
MY_LIST_PATH = finder.DATA_DIR / "my_list.json"

STOPWORDS = set("""
a about above after again against all also although am an and any are as at be because been
before being below between both but by can could did do does doing down during each either
else even ever every few for from further had has have having he her here hers herself him
himself his how however i if in into is it its itself just last least like made make many
may might more most much must my myself never next no nor not now of off often on once one
only or other our ours out over own said same say says see she should since so some such
than that the their theirs them themselves then there these they this those though through
thus to too two under until up upon us very was we well were what when where whether which
while who whom whose why will with within without would yet you your yours yourself
came come comes went gone goes thing things time times people man men woman women day days
year years way ways part place able among across along around
""".split())

NAME_PATTERN = re.compile(
    r"\b[A-Z][a-zA-Z'\-]+(?:\s+(?:of|the|de|du|la|von|van|upon|on|in|and)\s+[A-Z][a-zA-Z'\-]+"
    r"|\s+[A-Z][a-zA-Z'\-]+){0,3}")
WORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z'\-]{2,}")
YEAR_PATTERN = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")


# ---------- text analysis (free) ----------

def analyze_passage(text):
    """Find named phrases, key words and years in a passage."""
    phrases = Counter()
    for m in NAME_PATTERN.finditer(text):
        words = m.group(0).split()
        if words and words[0].lower() in STOPWORDS:
            words = words[1:]  # drop a leading "The", "After", etc.
        if not words:
            continue
        phrase = " ".join(words)
        if len(words) == 1 and (phrase.lower() in STOPWORDS or len(phrase) < 4):
            continue
        phrases[phrase] += 1

    terms = Counter()
    for w in WORD_PATTERN.findall(text):
        lw = w.lower()
        if lw not in STOPWORDS and len(lw) >= 4:
            terms[lw] += 1

    ranked_phrases = sorted(phrases, key=lambda p: phrases[p] * (2 if " " in p else 1), reverse=True)
    ranked_terms = sorted(terms, key=lambda t: terms[t] * (1 + len(t) / 12), reverse=True)
    # Drop single words already covered by a top phrase, so "fire" does not repeat "Great Fire"
    covered = {w.lower() for p in ranked_phrases[:10] for w in p.split()}
    ranked_terms = [t for t in ranked_terms if t not in covered] or ranked_terms
    years = sorted({int(y) for y in YEAR_PATTERN.findall(text)})
    return {"phrases": ranked_phrases[:10], "terms": ranked_terms[:12], "years": years}


def build_queries(analysis, count):
    queries = []
    for p in analysis["phrases"]:
        if p not in queries:
            queries.append(p)
    terms = analysis["terms"]
    for i in range(min(len(terms) - 1, 5)):
        pair = f"{terms[i]} {terms[i + 1]}"
        if pair not in queries:
            queries.append(pair)
    for t in terms:
        if t not in queries:
            queries.append(t)
    return queries[:count]


def passage_key_terms(analysis):
    return [p.lower() for p in analysis["phrases"]] + analysis["terms"]


def query_terms(query):
    return [w.lower() for w in WORD_PATTERN.findall(query) if w.lower() not in STOPWORDS]


# ---------- caching ----------

_cache = {}
_cache_lock = threading.Lock()


def cached_call(fn, name, query, ymin, ymax):
    key = (name, query, ymin, ymax)
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_SECONDS:
        return [dict(r) for r in hit[1]]
    results = fn(query, ymin, ymax)
    with _cache_lock:
        _cache[key] = (now, results)
    return [dict(r) for r in results]


# ---------- grouping and relevance ----------

def group_records(records, term_map):
    """Merge duplicates within each search and score relevance."""
    groups = {}
    for r in records:
        norm = re.sub(r"[^a-z0-9]", "", r["title"].lower())[:60]
        key = ("untitled", id(r)) if r["title"] == "(untitled)" else (r["search"], norm, r["year"])
        g = groups.get(key)
        if g is None:
            g = dict(r, sources=[], links=[], queries=set())
            groups[key] = g
        if r["source"] not in g["sources"]:
            g["sources"].append(r["source"])
        if r["url"] and r["url"] not in g["links"]:
            g["links"].append(r["url"])
        g["queries"].add(r["query"])
        if g["readers"] is None:
            g["readers"] = r["readers"]
        if not g["authors"]:
            g["authors"] = r["authors"]

    out = []
    for g in groups.values():
        g["source"] = ", ".join(g["sources"])
        g["url"] = g["links"][0] if g["links"] else ""
        g["hits"] = len(g["queries"])
        hay = f"{g['title']} {g['authors']}".lower()
        terms = set(term_map.get(g["search"], []))
        g["overlap"] = sum(1 for t in terms if len(t) >= 3 and t in hay)
        g["rank"] = g["hits"] * 2 + g["overlap"] * 3
        out.append(g)
    return out


# ---------- window ----------

class App:
    COLUMNS = ("rank", "title", "authors", "year", "source", "readers", "search")
    HEADINGS = {"rank": "Relevance", "title": "Title", "authors": "Author(s)", "year": "Year",
                "source": "Found in", "readers": "Readers", "search": "Search used"}
    WIDTHS = {"rank": 85, "title": 330, "authors": 190, "year": 60, "source": 210,
              "readers": 80, "search": 170}

    def __init__(self, root):
        self.root = root
        self.results = []
        self.shown = []
        self.src = {}
        self.search_id = 0
        self.sort_col = None
        self.sort_rev = False
        self.q = queue.Queue()
        self.last_notes = []

        style = ttk.Style(root)
        style.configure(".", font=("Segoe UI", 10))
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("Hint.TLabel", foreground="#555555")
        style.configure("Go.TButton", font=("Segoe UI", 11, "bold"), padding=6)

        root.title("Book & Archive Event Finder")
        root.geometry("1280x820")
        root.minsize(1000, 680)

        self.settings = finder.load_json(finder.SETTINGS_PATH, {})
        self._build_menu()
        self._build_inputs()
        self._build_sources()
        self._build_status()
        self._build_results()

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self._poll)
        self._set_details(
            "Welcome.\n\n"
            "1. Type a topic and press Search, or paste a passage you have read.\n\n"
            "2. Choose where to look, the years, and how thorough to be.\n\n"
            "3. Click a result for details. Double-click to open it.\n\n"
            "Save useful results to My list (right-click) to come back to them later.")

    # --- layout ---

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Search a topic", command=lambda: self.notebook.select(self.tab_topic))
        file_menu.add_command(label="Find books like a passage", command=lambda: self.notebook.select(self.tab_text))
        file_menu.add_command(label="Batch list from file...", command=self.batch_from_file)
        file_menu.add_separator()
        file_menu.add_command(label="Show My list", command=self.show_my_list)
        file_menu.add_command(label="Export results to CSV...", command=self.export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="API Keys...", command=self.open_keys)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="How to use", command=self.show_help)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menubar)

    def _build_inputs(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="x", padx=12, pady=(10, 4))

        # Tab 1: topic
        self.tab_topic = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(self.tab_topic, text="  Search a topic  ")
        ttk.Label(self.tab_topic, text="Type an event, person, place or idea.",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(self.tab_topic, text="Examples: Great Fire of London   |   plague doctors   |   "
                                       "Dutch tulip trade   |   Lisbon earthquake 1755",
                  style="Hint.TLabel").pack(anchor="w", pady=(2, 8))
        row = ttk.Frame(self.tab_topic)
        row.pack(fill="x")
        self.query = tk.StringVar()
        self.topic_box = ttk.Combobox(row, textvariable=self.query,
                                      values=self.settings.get("history", []), font=("Segoe UI", 12))
        self.topic_box.pack(side="left", fill="x", expand=True, ipady=4)
        self.topic_box.bind("<Return>", lambda e: self.search_topic())
        self.topic_box.focus()
        ttk.Button(row, text="Search", style="Go.TButton", command=self.search_topic).pack(side="left", padx=(10, 0))

        # Tab 2: passage
        self.tab_text = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(self.tab_text, text="  Find books like a passage  ")
        ttk.Label(self.tab_text, text="Paste a paragraph or page you have read.",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(self.tab_text, text="The program picks out the names, events and key words in your text "
                                      "and finds books that discuss them.", style="Hint.TLabel").pack(anchor="w", pady=(2, 8))
        self.passage = tk.Text(self.tab_text, height=6, wrap="word", font=("Segoe UI", 11), undo=True)
        self.passage.pack(fill="x")
        btns = ttk.Frame(self.tab_text)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="Find similar", style="Go.TButton", command=self.search_passage).pack(side="left")
        ttk.Button(btns, text="Use years from passage", command=self.use_passage_years).pack(side="left", padx=8)
        ttk.Button(btns, text="Clear", command=lambda: self.passage.delete("1.0", "end")).pack(side="left")

        # Tab 3: batch
        self.tab_batch = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(self.tab_batch, text="  Batch list from file  ")
        ttk.Label(self.tab_batch, text="Search many topics at once.", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(self.tab_batch, text="Use a .txt file with one topic per line, or a .csv with topics in the "
                                       "first column. Up to 200 topics.", style="Hint.TLabel").pack(anchor="w", pady=(2, 8))
        ttk.Button(self.tab_batch, text="Choose list file...", style="Go.TButton",
                   command=self.batch_from_file).pack(anchor="w")

        # Years and thoroughness, shown above all tabs
        years = ttk.Frame(self.root, padding=(12, 0))
        years.pack(fill="x")
        ttk.Label(years, text="Published:").pack(side="left")
        self.year_preset = tk.StringVar()
        names = [name for name, _ in YEAR_PRESETS]
        preset_cb = ttk.Combobox(years, textvariable=self.year_preset, values=names, state="readonly", width=14)
        preset_cb.pack(side="left", padx=6)
        preset_cb.bind("<<ComboboxSelected>>", lambda e: self.year_preset_selected())
        self.ymin = tk.StringVar(value=str(self.settings.get("ymin", 1450)))
        self.ymax = tk.StringVar(value=str(self.settings.get("ymax", 1800)))
        ttk.Label(years, text="from").pack(side="left", padx=(8, 2))
        ttk.Entry(years, textvariable=self.ymin, width=7).pack(side="left")
        ttk.Label(years, text="to").pack(side="left", padx=(8, 2))
        ttk.Entry(years, textvariable=self.ymax, width=7).pack(side="left")
        self._match_preset()
        for bound in (self.ymin, self.ymax):
            bound.trace_add("write", lambda *_: self._match_preset())

        ttk.Label(years, text="Thoroughness:").pack(side="left", padx=(24, 2))
        self.thorough = tk.StringVar(value=self.settings.get("thoroughness", "Normal"))
        ttk.Combobox(years, textvariable=self.thorough, values=[n for n, _ in THOROUGHNESS],
                     state="readonly", width=10).pack(side="left")

    def _build_sources(self):
        box = ttk.LabelFrame(self.root, text="Where to look", padding=8)
        box.pack(fill="x", padx=12, pady=4)
        grid = ttk.Frame(box)
        grid.pack(fill="x")
        for i, (name, _, key_name) in enumerate(finder.SOURCES):
            var = tk.BooleanVar(value=True)
            btn = ttk.Checkbutton(grid, text=name, variable=var)
            btn.grid(row=i // 5, column=i % 5, sticky="w", padx=(0, 16), pady=1)
            self.src[name] = (btn, var, key_name)
        side = ttk.Frame(box)
        side.pack(fill="x", pady=(6, 0))
        ttk.Button(side, text="Select all", command=self.select_all).pack(side="left")
        ttk.Button(side, text="Free sources only", command=self.select_free).pack(side="left", padx=6)
        ttk.Button(side, text="Select none", command=self.select_none).pack(side="left")
        self.refresh_sources()

    def _build_status(self):
        bottom = ttk.Frame(self.root, padding=(12, 4, 12, 8))
        bottom.pack(side="bottom", fill="x")
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status).pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(bottom, maximum=100, length=260)
        self.progress.pack(side="right")

    def _build_results(self):
        bar = ttk.Frame(self.root, padding=(12, 2))
        bar.pack(fill="x")
        ttk.Label(bar, text="Sort:").pack(side="left")
        self.sort_var = tk.StringVar(value=SORT_PRESETS[0])
        cb = ttk.Combobox(bar, textvariable=self.sort_var, values=SORT_PRESETS, state="readonly", width=17)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.sort_preset_selected())
        for text, cmd in [
            ("Export CSV", self.export_csv),
            ("Full text: Internet Archive", lambda: self.open_fulltext("ia")),
            ("Full text: HathiTrust", lambda: self.open_fulltext("hathi")),
            ("Save to My list", self.save_selected),
            ("Copy link", self.copy_link),
            ("Find similar", self.find_similar),
            ("Open", self.open_selected),
        ]:
            ttk.Button(bar, text=text, command=cmd).pack(side="right", padx=3)

        paned = ttk.PanedWindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=12, pady=6)
        left = ttk.Frame(paned)
        right = ttk.Frame(paned, padding=(10, 0))
        paned.add(left, weight=3)
        paned.add(right, weight=1)

        self.tree = ttk.Treeview(left, columns=self.COLUMNS, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        for c in self.COLUMNS:
            self.tree.heading(c, text=self.HEADINGS[c], command=lambda col=c: self.sort_by(col))
            self.tree.column(c, width=self.WIDTHS[c], anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_details)
        self.tree.bind("<Double-1>", self.open_selected)
        self.tree.bind("<Button-3>", self.show_row_menu)

        self.row_menu = tk.Menu(self.root, tearoff=0)
        self.row_menu.add_command(label="Open", command=self.open_selected)
        self.row_menu.add_command(label="Find similar", command=self.find_similar)
        self.row_menu.add_command(label="Save to My list", command=self.save_selected)
        self.row_menu.add_command(label="Copy link", command=self.copy_link)

        ttk.Label(right, text="Details", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.details = tk.Text(right, wrap="word", font=("Segoe UI", 10), state="disabled",
                               bg="#fbfbfb", relief="flat", padx=6, pady=6)
        self.details.pack(fill="both", expand=True, pady=(4, 0))

    # --- background messages (handled on the main thread) ---

    def _poll(self):
        try:
            while True:
                self._handle(self.q.get_nowait())
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _handle(self, item):
        kind, sid = item[0], item[1]
        if sid != self.search_id:
            return
        if kind == "progress":
            done, total = item[2], item[3]
            self.progress["value"] = 100 * done / total if total else 100
            self.status.set(f"Searching... {done} of {total} lookups finished.")
        elif kind == "status":
            self.status.set(item[2])
        elif kind == "done":
            self._finish(item[2], item[3], item[4])
        elif kind == "error":
            self.status.set("The search stopped.")
            messagebox.showerror("Search stopped", item[2])

    # --- sources, years, settings ---

    def refresh_sources(self):
        for name, (btn, var, key_name) in self.src.items():
            missing = finder.key_missing(key_name)
            btn.config(text=name + (" (needs key)" if missing else ""))
            var.set(not missing)
            btn.state(["disabled"] if missing else ["!disabled"])

    def select_all(self):
        for name, (btn, var, key_name) in self.src.items():
            if not finder.key_missing(key_name):
                var.set(True)

    def select_free(self):
        for name, (btn, var, key_name) in self.src.items():
            var.set(key_name is None)

    def select_none(self):
        for name, (btn, var, key_name) in self.src.items():
            var.set(False)

    def year_preset_selected(self):
        choice = dict(YEAR_PRESETS).get(self.year_preset.get())
        if choice:
            self.ymin.set(str(choice[0]))
            self.ymax.set(str(choice[1]))
        self._match_preset()

    def _match_preset(self):
        current = (self.ymin.get(), self.ymax.get())
        for name, pair in YEAR_PRESETS:
            if pair and (str(pair[0]), str(pair[1])) == current:
                self.year_preset.set(name)
                return
        self.year_preset.set("Custom")

    def use_passage_years(self):
        text = self.passage.get("1.0", "end")
        years = sorted({int(y) for y in YEAR_PATTERN.findall(text)})
        if not years:
            messagebox.showinfo("Years", "No years (such as 1666) were found in the passage.")
            return
        self.ymin.set(str(max(0, years[0] - 10)))
        self.ymax.set(str(years[-1] + 10))
        self._match_preset()
        self.status.set(f"Years set from the passage: {years[0] - 10} to {years[-1] + 10}.")

    def open_keys(self):
        finder.KeysWindow(self.root, on_saved=self.refresh_sources)

    def _save_settings(self):
        history = self.settings.get("history", [])
        try:
            finder.save_json(finder.SETTINGS_PATH, {
                "ymin": self.ymin.get(), "ymax": self.ymax.get(),
                "thoroughness": self.thorough.get(), "history": history,
            })
        except OSError:
            pass

    def _remember_topic(self, q):
        history = [q] + [h for h in self.settings.get("history", []) if h.lower() != q.lower()]
        self.settings["history"] = history[:HISTORY_LIMIT]
        self.topic_box.config(values=self.settings["history"])
        self._save_settings()

    def _read_years(self):
        try:
            lo, hi = int(self.ymin.get()), int(self.ymax.get())
        except ValueError:
            messagebox.showerror("Years", "Years must be numbers, for example 1450 and 1800.")
            return None
        if lo > hi:
            messagebox.showerror("Years", "The first year must not be after the last year.")
            return None
        return lo, hi

    def _chosen_sources(self):
        return [(name, fn) for name, fn, key_name in finder.SOURCES
                if self.src[name][1].get() and not finder.key_missing(key_name)]

    # --- starting searches ---

    def search_topic(self):
        q = self.query.get().strip()
        if not q:
            self.status.set("Type a topic first.")
            return
        self._remember_topic(q)
        self._start(pairs=[(q, q)])

    def search_passage(self):
        text = self.passage.get("1.0", "end").strip()
        if len(text) < 40:
            messagebox.showinfo("More text needed", "Paste at least a sentence or two (about 40 characters or more).")
            return
        self._start(passage=text)

    def find_similar(self):
        row = self.selected_row()
        if not row:
            self.status.set("Click a result first.")
            return
        text = f"{row['title']}. {row['authors']}".strip()
        self.passage.delete("1.0", "end")
        self.passage.insert("1.0", text)
        self.notebook.select(self.tab_text)
        self._start(passage=text)

    def batch_from_file(self):
        path = filedialog.askopenfilename(title="Choose a list of topics",
                                          filetypes=[("Topic lists", "*.txt *.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            topics = v5.read_topics(path)
        except (OSError, UnicodeDecodeError) as e:
            messagebox.showerror("Import failed", f"Could not read that file:\n{e}")
            return
        if not topics:
            messagebox.showinfo("Batch", "No topics were found in that file.")
            return
        if len(topics) > 200:
            messagebox.showerror("Batch", f"That file has {len(topics)} topics. Split it into files of 200 or fewer.")
            return
        if len(topics) > 25 and not messagebox.askyesno(
                "Batch", f"This searches {len(topics)} topics and may take several minutes. Continue?"):
            return
        self.notebook.select(self.tab_batch)
        self._start(pairs=[(t, t) for t in topics])

    def _start(self, pairs=None, passage=None):
        years = self._read_years()
        if not years:
            return
        chosen = self._chosen_sources()
        if not chosen:
            messagebox.showerror("Sources", "Select at least one source under 'Where to look'.")
            return
        self._save_settings()
        self.search_id += 1
        sid = self.search_id
        self.results, self.shown = [], []
        self.tree.delete(*self.tree.get_children())
        self._set_details("Searching...")
        self.progress["value"] = 0
        self.status.set("Starting search...")
        count = dict(THOROUGHNESS).get(self.thorough.get(), 5)
        job = {"pairs": pairs, "passage": passage, "count": count}
        threading.Thread(target=self._worker, args=(sid, job, years[0], years[1], chosen),
                         daemon=True).start()

    # --- background work (no Tk calls here) ---

    def _worker(self, sid, job, ymin, ymax, chosen):
        try:
            notes = []
            if job["passage"] is not None:
                analysis = analyze_passage(job["passage"])
                queries = build_queries(analysis, job["count"])
                if not queries:
                    self.q.put(("done", sid, [], set(),
                                ["no names or key words found; try a longer passage"]))
                    return
                pairs = [("Similar passage", q) for q in queries]
                term_map = {"Similar passage": passage_key_terms(analysis)}
                notes.append("searched for: " + ", ".join(queries))
                if analysis["years"]:
                    notes.append(f"years mentioned: {analysis['years'][0]} to {analysis['years'][-1]}")
            else:
                pairs = job["pairs"]
                term_map = {label: query_terms(query) for label, query in pairs}

            records, errors = self._run_pairs(sid, pairs, ymin, ymax, chosen)
            if sid != self.search_id:
                return
            groups = group_records(records, term_map)
            self.q.put(("done", sid, groups, errors, notes))
        except Exception as e:
            self.q.put(("error", sid, str(e)))

    def _run_pairs(self, sid, pairs, ymin, ymax, chosen):
        records, errors = [], set()
        total = len(pairs) * len(chosen)
        done = 0
        with ThreadPoolExecutor(max_workers=finder.MAX_WORKERS) as ex:
            futures = {ex.submit(cached_call, fn, name, query, ymin, ymax): (label, query, name)
                       for label, query in pairs for name, fn in chosen}
            for fut in as_completed(futures):
                if sid != self.search_id:
                    for f in futures:
                        f.cancel()
                    return [], set()
                label, query, name = futures[fut]
                done += 1
                try:
                    for r in fut.result():
                        r["search"] = label
                        r["query"] = query
                        records.append(r)
                except Exception:
                    errors.add(name)
                self.q.put(("progress", sid, done, total))
        return records, errors

    # --- showing results ---

    def _finish(self, groups, errors, notes):
        self.results = groups
        self.last_notes = notes
        self.refresh_table()
        self.progress["value"] = 100
        msg = f"{len(groups)} matches found."
        if not groups:
            msg += " Try different or broader words, or turn on more sources."
        if errors:
            msg += "  Could not reach: " + ", ".join(sorted(errors)) + "."
        self.status.set(msg)
        if groups:
            self._set_details("Select a match to see its details.")
        else:
            self._set_details("No matches.\n\n" + "\n".join(notes) +
                              "\n\nTry a broader topic, a longer passage, or more sources.")

    def sort_by(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, False
        self.refresh_table()

    def sort_preset_selected(self):
        self.sort_col = None
        self.refresh_table()

    def refresh_table(self):
        items = list(self.results)
        if self.sort_col:
            key = "rank" if self.sort_col == "rank" else self.sort_col
            items = finder.sort_rows(items, key, self.sort_rev)
        else:
            col, rev = PRESET_SORTS.get(self.sort_var.get(), (None, False))
            if col:
                items = finder.sort_rows(items, col, rev)
        self.shown = items
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(items):
            self.tree.insert("", "end", iid=str(i), values=(
                r.get("rank", ""), r["title"], r["authors"], r.get("year") or "?", r["source"],
                "?" if r.get("readers") is None else r["readers"], r.get("search", ""),
            ))

    def selected_row(self):
        sel = self.tree.selection()
        if not sel:
            return None
        idx = int(sel[0])
        return self.shown[idx] if idx < len(self.shown) else None

    def show_details(self, _event=None):
        row = self.selected_row()
        if not row:
            return
        lines = [row["title"], "",
                 f"Author(s): {row['authors'] or 'unknown'}",
                 f"Year: {row.get('year') or 'unknown'}",
                 f"Found in: {row['source']}",
                 f"Readers/downloads: {'unknown' if row.get('readers') is None else row['readers']}",
                 f"Search used: {row.get('search', '')}",
                 f"Relevance: {row.get('rank', 0)} (found by {row.get('hits', 1)} search(es), "
                 f"{row.get('overlap', 0)} key term(s) in the title or author)"]
        if self.last_notes and row.get("search") == "Similar passage":
            lines += ["", *self.last_notes]
        lines += ["", "Links:"] + (row.get("links", [])[:5] or ["(none)"])
        lines += ["", "Tip: 'Find similar' searches again using this book."]
        self._set_details("\n".join(lines))

    def _set_details(self, text):
        self.details.config(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.config(state="disabled")

    def show_row_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.tree.selection_set(iid)
            self.row_menu.tk_popup(event.x_root, event.y_root)

    def open_selected(self, _event=None):
        row = self.selected_row()
        if row and row.get("url"):
            webbrowser.open(row["url"])

    def copy_link(self):
        row = self.selected_row()
        if row and row.get("url"):
            self.root.clipboard_clear()
            self.root.clipboard_append(row["url"])
            self.status.set("Link copied to clipboard.")

    # --- My list ---

    def save_selected(self):
        row = self.selected_row()
        if not row:
            self.status.set("Click a result first.")
            return
        data = finder.load_json(MY_LIST_PATH, {"items": []})
        items = data.get("items", [])
        key = (row["title"].lower(), row.get("url", ""))
        if any((i.get("title", "").lower(), i.get("url", "")) == key for i in items):
            self.status.set("That item is already in My list.")
            return
        items.append({"title": row["title"], "authors": row["authors"], "year": row.get("year"),
                      "source": row["source"], "url": row.get("url", ""), "search": row.get("search", "")})
        try:
            finder.save_json(MY_LIST_PATH, {"items": items})
        except OSError as e:
            messagebox.showerror("Save failed", str(e))
            return
        self.status.set(f"Saved to My list ({len(items)} items).")

    def show_my_list(self):
        items = finder.load_json(MY_LIST_PATH, {"items": []}).get("items", [])
        if not items:
            messagebox.showinfo("My list", "Your list is empty. Right-click a result and choose 'Save to My list'.")
            return
        self.results = [dict(i, readers=None, hits=1, rank=0, overlap=0,
                             links=[i["url"]] if i.get("url") else []) for i in items]
        self.sort_col = None
        self.last_notes = []
        self.refresh_table()
        self._set_details("Select a saved match to see its details.")
        self.status.set(f"Showing My list: {len(items)} saved items.")

    # --- export and help ---

    def open_fulltext(self, which):
        q = self.query.get().strip()
        if not q:
            messagebox.showinfo("Search", "Type a topic first.")
            return
        enc = urllib.parse.quote(q)
        if which == "hathi":
            url = f"https://babel.hathitrust.org/cgi/ls?q1={enc};anyall1=phrase;lmt=ft"
        else:
            url = f"https://archive.org/search?query={enc}&sin=TXT"
        webbrowser.open(url)

    def export_csv(self):
        if not self.shown:
            messagebox.showinfo("Export", "Nothing to export yet.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                            filetypes=[("CSV file", "*.csv")],
                                            initialfile="results.csv")
        if not path:
            return
        fields = ["search", "title", "authors", "year", "source", "rank", "hits", "overlap", "readers", "url"]
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
                w.writeheader()
                for r in self.shown:
                    fields_to_write = dict(r, url="; ".join(r.get("links", [])) or r.get("url", ""))
                    w.writerow({k: "'" + v if isinstance(v, str) and
                                (v.startswith(("\t", "\r", "\n")) or v.lstrip().startswith(("=", "+", "-", "@")))
                                else v for k, v in fields_to_write.items()})
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))
            return
        self.status.set(f"Saved {len(self.shown)} rows to {path}")

    def show_help(self):
        messagebox.showinfo("How to use", (
            "Search a topic: type an event or idea and press Search. Previous searches appear in the box.\n\n"
            "Find books like a passage: paste a paragraph you have read and press Find similar. "
            "The program looks for names, events and key words in your text.\n\n"
            "Relevance: higher means the book was found by more searches and its title or author "
            "contains more of the key words.\n\n"
            "Thoroughness: Quick is fastest; Thorough runs more searches.\n\n"
            "Batch list: search many topics from a .txt or .csv file.\n\n"
            "My list: right-click a result and choose Save to My list. Open it from File > Show My list.\n\n"
            "Everything runs on free public collections. No AI or accounts are required, "
            "though some sources ask for a free key."))

    def on_close(self):
        self._save_settings()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
