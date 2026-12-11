"""
Book, Archive & Museum Event Finder (v4)
Windows 10, Python 3.10+, no extra packages needed.

Searches 15 public collection APIs at once and merges duplicate records found
in more than one collection. Sources that need a free key are switched on once
you paste their key into the "API Keys" window.

Settings and keys are saved in:  C:\\Users\\<you>\\BookEventFinder\\

"Least-read first" uses reader or download counts as a rough obscurity proxy
where a source provides them. No database can prove a work has never been read.

Run:  python book_event_finder_v4.py
"""

import csv
import json
import os
import tempfile
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import tkinter as tk

from tkinter import ttk, filedialog, messagebox

USER_AGENT = "BookEventFinder/4.0 (personal research tool)"
TIMEOUT = 25
RETRIES = 2
MAX_WORKERS = 8

DATA_DIR = Path.home() / "BookEventFinder"
CONFIG_PATH = DATA_DIR / "api_keys.json"
SETTINGS_PATH = DATA_DIR / "settings.json"

# Keys that work out of the box. Everything else starts blank.
DEFAULT_KEYS = {
    "smithsonian": "DEMO_KEY",
    "dpla": "",
    "europeana": "api2demo",
    "harvard": "",
    "rijksmuseum": "",
}

# Where to get each key: display name, sign-up page
KEY_INFO = {
    "smithsonian": ("Smithsonian", "https://api.data.gov/signup"),
    "dpla": ("Digital Public Library of America", "https://dp.la/info/developers/codex/policies/#get-a-key"),
    "europeana": ("Europeana", "https://pro.europeana.eu/page/get-api"),
    "harvard": ("Harvard Art Museums", "https://harvardartmuseums.org/collections/api"),
    "rijksmuseum": ("Rijksmuseum", "https://data.rijksmuseum.nl/object-metadata/api/"),
}


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else default
    except (OSError, ValueError):
        return default


def load_keys():
    keys = dict(DEFAULT_KEYS)
    saved = load_json(CONFIG_PATH, {})
    keys.update({k: v for k, v in saved.items() if isinstance(v, str)})
    return keys


def save_json(path, data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def save_key_config(changes):
    """Update the key file without losing keys saved by another interface."""
    try:
        with open(CONFIG_PATH, encoding="utf-8") as file:
            saved = json.load(file)
    except FileNotFoundError:
        saved = {}
    if not isinstance(saved, dict):
        raise ValueError("The API key file must contain a JSON object.")
    saved.update(changes)
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".api_keys_", suffix=".tmp", dir=CONFIG_PATH.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(saved, file, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, CONFIG_PATH)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass
    return saved


API_KEYS = load_keys()


# ---------- helpers ----------

def http_json(url):
    """GET a URL and parse JSON. Retries server errors, rate limits and network glitches."""
    last_error = None
    for attempt in range(RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise  # bad request or bad key: retrying will not help
            last_error = e
        except (urllib.error.URLError, TimeoutError) as e:
            last_error = e
        time.sleep(1.5 * (attempt + 1))
    raise last_error


def solr_safe(text):
    """Remove characters that have special meaning in Solr/Lucene query syntax."""
    return re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', " ", text).strip()


def parse_year(value):
    if isinstance(value, dict):
        value = value.get("displayDate") or value.get("begin") or ""
    m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(value or ""))
    return int(m.group(1)) if m else None


def first(value):
    if isinstance(value, list):
        return first(value[0]) if value else ""
    if isinstance(value, dict):
        return value.get("displayDate") or value.get("name") or value.get("label") or ""
    return value or ""


def join_names(value, limit=3):
    if isinstance(value, list):
        return ", ".join(str(first(v)) for v in value[:limit] if first(v))
    return str(first(value))


def make(title, authors, year, source, readers, url):
    return {
        "title": str(first(title)).strip() or "(untitled)",
        "authors": join_names(authors),
        "year": year,
        "source": source,
        "readers": readers,
        "url": url or "",
    }


def in_range(year, ymin, ymax):
    return year is None or ymin <= year <= ymax


def merge_duplicates(items):
    """Combine records that share a normalized title and year, keeping every source."""
    merged = {}
    for i, r in enumerate(items):
        norm = re.sub(r"[^a-z0-9]", "", r["title"].lower())[:60]
        key = (norm, r["year"]) if r["title"] != "(untitled)" else ("untitled", i)
        if key not in merged:
            merged[key] = dict(r, sources=[r["source"]], links=[r["url"]] if r["url"] else [])
            continue
        m = merged[key]
        if r["source"] not in m["sources"]:
            m["sources"].append(r["source"])
        if r["url"] and r["url"] not in m["links"]:
            m["links"].append(r["url"])
        if m["readers"] is None:
            m["readers"] = r["readers"]
        if not m["authors"]:
            m["authors"] = r["authors"]
    out = []
    for m in merged.values():
        m["source"] = ", ".join(m["sources"])
        m["url"] = m["links"][0] if m["links"] else ""
        out.append(m)
    return out


# ---------- library and archive sources ----------

def search_openlibrary(q, ymin, ymax, limit=50):
    params = {
        "q": f"{solr_safe(q)} first_publish_year:[{ymin} TO {ymax}]",
        "limit": limit,
        "fields": "key,title,author_name,first_publish_year,already_read_count,want_to_read_count",
    }
    data = http_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(params))
    out = []
    for d in data.get("docs", []):
        counts = [c for c in (d.get("already_read_count"), d.get("want_to_read_count")) if c is not None]
        out.append(make(d.get("title"), d.get("author_name"), d.get("first_publish_year"),
                        "Open Library", sum(counts) if counts else None,
                        "https://openlibrary.org" + d.get("key", "")))
    return out


def search_internet_archive(q, ymin, ymax, limit=50):
    params = [
        ("q", f"({solr_safe(q)}) AND mediatype:texts AND year:[{ymin} TO {ymax}]"),
        ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "creator"),
        ("fl[]", "year"), ("fl[]", "downloads"),
        ("rows", limit), ("page", 1), ("output", "json"),
    ]
    data = http_json("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params))
    out = []
    for d in data.get("response", {}).get("docs", []):
        out.append(make(d.get("title"), d.get("creator"), parse_year(d.get("year")),
                        "Internet Archive", d.get("downloads"),
                        f"https://archive.org/details/{d.get('identifier', '')}"))
    return out


def search_loc_books(q, ymin, ymax, limit=50):
    data = http_json("https://www.loc.gov/books/?" + urllib.parse.urlencode({"q": q, "fo": "json", "c": limit}))
    out = []
    for r in data.get("results", []):
        year = parse_year(r.get("date"))
        if in_range(year, ymin, ymax):
            out.append(make(r.get("title"), r.get("contributor"), year,
                            "Library of Congress", None, r.get("url")))
    return out


def search_chronicling_america(q, ymin, ymax, limit=50):
    params = {"andtext": q, "format": "json", "rows": limit,
              "date1": ymin, "date2": ymax, "dateFilterType": "yearRange"}
    data = http_json("https://chroniclingamerica.loc.gov/search/pages/results/?" + urllib.parse.urlencode(params))
    out = []
    for it in data.get("items", []):
        year = parse_year(it.get("date"))
        if in_range(year, ymin, ymax):
            out.append(make(it.get("title"), None, year, "Chronicling America (newspapers)",
                            None, "https://chroniclingamerica.loc.gov" + it.get("id", "")))
    return out


def search_gutenberg(q, ymin, ymax, limit=50):
    # Gutenberg does not store publication years, so year filtering is not possible here.
    data = http_json("https://gutendex.com/books/?" + urllib.parse.urlencode({"search": q}))
    out = []
    for b in data.get("results", [])[:limit]:
        authors = [a.get("name", "") for a in b.get("authors", [])]
        url = b.get("formats", {}).get("text/html") or f"https://www.gutenberg.org/ebooks/{b.get('id')}"
        out.append(make(b.get("title"), authors, None, "Project Gutenberg",
                        b.get("download_count"), url))
    return out


def search_dpla(q, ymin, ymax, limit=50):
    params = {"q": q, "api_key": API_KEYS["dpla"], "page_size": limit}
    data = http_json("https://api.dp.la/v2/items?" + urllib.parse.urlencode(params))
    out = []
    for d in data.get("docs", []):
        sr = d.get("sourceResource", {})
        year = parse_year(first(sr.get("date")))
        if in_range(year, ymin, ymax):
            out.append(make(sr.get("title"), sr.get("creator"), year,
                            "DPLA", None, d.get("isShownAt")))
    return out


def search_europeana(q, ymin, ymax, limit=50):
    params = {"wskey": API_KEYS["europeana"], "query": q, "rows": limit}
    data = http_json("https://api.europeana.eu/record/v2/search.json?" + urllib.parse.urlencode(params))
    out = []
    for it in data.get("items", []):
        year = parse_year(first(it.get("year")))
        if in_range(year, ymin, ymax):
            out.append(make(it.get("title"), it.get("dcCreator"), year,
                            "Europeana", None, it.get("guid")))
    return out


def search_tna(q, ymin, ymax, limit=50):
    params = {"sps.searchQuery": q, "sps.resultsPageSize": limit}
    data = http_json("https://discovery.nationalarchives.gov.uk/API/search/records?"
                     + urllib.parse.urlencode(params))
    out = []
    for r in data.get("records", []):
        year = parse_year(r.get("coveringDates") or r.get("startDate"))
        if in_range(year, ymin, ymax):
            out.append(make(r.get("title"), r.get("creator"), year, "UK National Archives",
                            None, f"https://discovery.nationalarchives.gov.uk/details/r/{r.get('id', '')}"))
    return out


def search_wellcome(q, ymin, ymax, limit=50):
    params = {"query": q, "pageSize": limit, "include": "production,contributors"}
    data = http_json("https://api.wellcomecollection.org/catalogue/v2/works?"
                     + urllib.parse.urlencode(params))
    out = []
    for r in data.get("results", []):
        prod = (r.get("production") or [{}])[0]
        label = (prod.get("dates") or [{}])[0].get("label", "")
        year = parse_year(label)
        if in_range(year, ymin, ymax):
            names = [c.get("agent", {}).get("label", "") for c in r.get("contributors", [])]
            out.append(make(r.get("title"), names, year, "Wellcome Collection",
                            None, f"https://wellcomecollection.org/works/{r.get('id', '')}"))
    return out


# ---------- museum sources ----------

def search_smithsonian(q, ymin, ymax, limit=50):
    params = {"q": q, "rows": limit, "api_key": API_KEYS["smithsonian"]}
    data = http_json("https://api.si.edu/openaccess/api/v1.0/search?" + urllib.parse.urlencode(params))
    out = []
    for row in data.get("response", {}).get("rows", []):
        content = row.get("content", {})
        dates = content.get("indexedStructured", {}).get("date", [])
        year = parse_year(dates[0] if dates else None)
        names = [n.get("content", "") for n in content.get("freetext", {}).get("name", [])]
        if in_range(year, ymin, ymax):
            out.append(make(row.get("title"), names, year, "Smithsonian",
                            None, f"https://www.si.edu/object/{row.get('id', '')}"))
    return out


def search_met(q, ymin, ymax, limit=50):
    # The Met search returns only IDs, so each object needs its own request. Fetch them in parallel.
    ids = http_json("https://collectionapi.metmuseum.org/public/collection/v1/search?"
                    + urllib.parse.urlencode({"q": q})).get("objectIDs") or []
    ids = ids[:min(limit, 25)]

    def fetch(oid):
        try:
            return http_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        objects = list(ex.map(fetch, ids))
    out = []
    for o in objects:
        if not o:
            continue
        year = o.get("objectBeginDate") or None
        if in_range(year, ymin, ymax):
            out.append(make(o.get("title"), o.get("artistDisplayName"), year,
                            "Met Museum", None, o.get("objectURL")))
    return out


def search_artic(q, ymin, ymax, limit=50):
    params = {"q": q, "limit": limit, "fields": "id,title,artist_display,date_start"}
    data = http_json("https://api.artic.edu/api/v1/artworks/search?" + urllib.parse.urlencode(params))
    out = []
    for a in data.get("data", []):
        year = a.get("date_start") or None
        if in_range(year, ymin, ymax):
            out.append(make(a.get("title"), a.get("artist_display"), year,
                            "Art Institute of Chicago", None, f"https://www.artic.edu/artworks/{a.get('id')}"))
    return out


def search_cleveland(q, ymin, ymax, limit=50):
    data = http_json("https://openaccess-api.clevelandart.org/api/artworks/?"
                     + urllib.parse.urlencode({"q": q, "limit": limit}))
    out = []
    for a in data.get("data", []):
        year = parse_year(a.get("creation_date"))
        creators = [c.get("description", "") for c in a.get("creators", [])]
        if in_range(year, ymin, ymax):
            out.append(make(a.get("title"), creators, year, "Cleveland Museum of Art",
                            None, a.get("url")))
    return out


def search_harvard(q, ymin, ymax, limit=50):
    params = {"apikey": API_KEYS["harvard"], "q": q, "size": limit,
              "fields": "title,people,dated,datebegin,url"}
    data = http_json("https://api.harvardartmuseums.org/object?" + urllib.parse.urlencode(params))
    out = []
    for r in data.get("records", []):
        year = r.get("datebegin") or None
        people = [p.get("name", "") for p in r.get("people", [])]
        if in_range(year, ymin, ymax):
            out.append(make(r.get("title"), people, year, "Harvard Art Museums",
                            None, r.get("url")))
    return out


def search_rijks(q, ymin, ymax, limit=50):
    params = {"key": API_KEYS["rijksmuseum"], "q": q, "ps": limit}
    data = http_json("https://www.rijksmuseum.nl/api/en/collection?" + urllib.parse.urlencode(params))
    out = []
    for o in data.get("artObjects", []):
        year = o.get("dating", {}).get("sortingDate") or None
        if in_range(year, ymin, ymax):
            out.append(make(o.get("longTitle") or o.get("title"), o.get("principalOrFirstMaker"),
                            year, "Rijksmuseum", None, o.get("links", {}).get("web")))
    return out


# name, function, API key name required (None = no key needed)
SOURCES = [
    ("Open Library", search_openlibrary, None),
    ("Internet Archive", search_internet_archive, None),
    ("Library of Congress books", search_loc_books, None),
    ("Chronicling America", search_chronicling_america, None),
    ("Project Gutenberg", search_gutenberg, None),
    ("Wellcome Collection", search_wellcome, None),
    ("UK National Archives", search_tna, None),
    ("Europeana", search_europeana, "europeana"),
    ("DPLA", search_dpla, "dpla"),
    ("Smithsonian", search_smithsonian, "smithsonian"),
    ("Met Museum", search_met, None),
    ("Art Institute of Chicago", search_artic, None),
    ("Cleveland Museum of Art", search_cleveland, None),
    ("Harvard Art Museums", search_harvard, "harvard"),
    ("Rijksmuseum", search_rijks, "rijksmuseum"),
]


def key_missing(key_name):
    return key_name is not None and not API_KEYS.get(key_name)


def sort_rows(items, col, reverse=False):
    """Sort by a column, always placing rows with no value at the end."""
    have = [r for r in items if r.get(col) not in (None, "")]
    lack = [r for r in items if r.get(col) in (None, "")]
    have.sort(key=lambda r: r[col].lower() if isinstance(r[col], str) else r[col], reverse=reverse)
    return have + lack


# ---------- API key window ----------

class KeysWindow(tk.Toplevel):
    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self.title("API Keys")
        self.resizable(False, False)
        self.on_saved = on_saved
        self.vars = {}

        frm = ttk.Frame(self, padding=14)
        frm.pack(fill="both")
        ttk.Label(frm, text="Paste each key below and press Save. Blank sources stay off.",
                  wraplength=520).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        for i, (key_name, (label, url)) in enumerate(KEY_INFO.items(), start=1):
            ttk.Label(frm, text=label).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=4)
            var = tk.StringVar(value=API_KEYS.get(key_name, ""))
            self.vars[key_name] = var
            ttk.Entry(frm, textvariable=var, width=42).grid(row=i, column=1, pady=4)
            ttk.Button(frm, text="Get key", command=lambda u=url: webbrowser.open(u)).grid(row=i, column=2, padx=(8, 0))

        row = len(KEY_INFO) + 1
        ttk.Label(frm, text=f"Saved to: {CONFIG_PATH}", foreground="gray").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(10, 0))
        btns = ttk.Frame(frm)
        btns.grid(row=row + 1, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=self.save).pack(side="right", padx=6)

    def save(self):
        changes = {key_name: var.get().strip() for key_name, var in self.vars.items()}
        try:
            saved = save_key_config(changes)
        except (OSError, ValueError, UnicodeError) as e:
            messagebox.showerror("Save failed", f"Could not write the key file:\n{e}", parent=self)
            return
        API_KEYS.update(saved)
        self.on_saved()
        self.destroy()


# ---------- main window ----------

class App:
    PRESETS = ["Least-read first", "Oldest first", "Newest first", "Source order"]
    COLUMNS = ("title", "authors", "year", "source", "readers")
    HEADINGS = {"title": "Title", "authors": "Author(s) / Creator", "year": "Year",
                "source": "Found in", "readers": "Readers / Downloads"}
    WIDTHS = {"title": 360, "authors": 220, "year": 60, "source": 230, "readers": 130}

    def __init__(self, root):
        self.root = root
        self.results = []
        self.shown = []
        self.src = {}
        self.search_id = 0
        self.sort_col = None
        self.sort_rev = False
        root.title("Book, Archive & Museum Event Finder")
        root.geometry("1200x740")

        settings = load_json(SETTINGS_PATH, {})

        top = ttk.Frame(root, padding=10)
        top.pack(fill="x")

        ttk.Label(top, text="Event or topic:").grid(row=0, column=0, sticky="w")
        self.query = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query, width=70)
        entry.grid(row=0, column=1, columnspan=5, sticky="we", padx=6, pady=2)
        entry.bind("<Return>", lambda e: self.start_search())
        entry.focus()

        ttk.Label(top, text="Published from:").grid(row=1, column=0, sticky="w")
        self.ymin = tk.StringVar(value=str(settings.get("ymin", 1450)))
        ttk.Entry(top, textvariable=self.ymin, width=8).grid(row=1, column=1, sticky="w", padx=6)
        ttk.Label(top, text="to:").grid(row=1, column=2, sticky="e")
        self.ymax = tk.StringVar(value=str(settings.get("ymax", 1800)))
        ttk.Entry(top, textvariable=self.ymax, width=8).grid(row=1, column=3, sticky="w")

        ttk.Label(top, text="Sort:").grid(row=1, column=4, sticky="e")
        self.sort = tk.StringVar(value=self.PRESETS[0])
        cb = ttk.Combobox(top, textvariable=self.sort, values=self.PRESETS, state="readonly", width=18)
        cb.grid(row=1, column=5, sticky="w", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.preset_selected())

        ttk.Label(top, text="Sources:").grid(row=2, column=0, sticky="nw", pady=(6, 0))
        srcs = ttk.Frame(top)
        srcs.grid(row=2, column=1, columnspan=5, sticky="w", pady=(6, 0))
        for i, (name, _, key_name) in enumerate(SOURCES):
            var = tk.BooleanVar(value=True)
            btn = ttk.Checkbutton(srcs, text=name, variable=var)
            btn.grid(row=i // 5, column=i % 5, sticky="w", padx=(0, 14))
            self.src[name] = (btn, var, key_name)
        self.refresh_sources()

        btns = ttk.Frame(top)
        btns.grid(row=3, column=0, columnspan=6, sticky="w", pady=(8, 0))
        ttk.Button(btns, text="Search", command=self.start_search).pack(side="left")
        ttk.Button(btns, text="API Keys...", command=self.open_keys).pack(side="left", padx=4)
        ttk.Button(btns, text="Full text: HathiTrust",
                   command=lambda: self.open_fulltext("hathi")).pack(side="left", padx=4)
        ttk.Button(btns, text="Full text: Internet Archive",
                   command=lambda: self.open_fulltext("ia")).pack(side="left")
        ttk.Button(btns, text="Export CSV", command=self.export_csv).pack(side="left", padx=4)

        self.tree = ttk.Treeview(root, columns=self.COLUMNS, show="headings", selectmode="browse")
        for c in self.COLUMNS:
            self.tree.heading(c, text=self.HEADINGS[c], command=lambda col=c: self.sort_by(col))
            self.tree.column(c, width=self.WIDTHS[c], anchor="w")
        self.tree.pack(fill="both", expand=True, padx=10, pady=(6, 0))
        self.tree.bind("<Double-1>", self.open_selected)
        self.tree.bind("<Button-3>", self.show_menu)

        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Open", command=self.open_selected)
        self.menu.add_command(label="Copy link", command=self.copy_link)

        self.status = tk.StringVar()
        ttk.Label(root, textvariable=self.status, padding=6).pack(fill="x")
        self.update_status_hint()

        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # --- settings ---

    def on_close(self):
        try:
            save_json(SETTINGS_PATH, {"ymin": self.ymin.get(), "ymax": self.ymax.get()})
        except OSError:
            pass
        self.root.destroy()

    # --- keys and source state ---

    def refresh_sources(self):
        for name, (btn, var, key_name) in self.src.items():
            missing = key_missing(key_name)
            btn.config(text=name + (" (needs key)" if missing else ""))
            var.set(not missing)
            btn.state(["disabled"] if missing else ["!disabled"])

    def open_keys(self):
        KeysWindow(self.root, on_saved=self.on_keys_saved)

    def on_keys_saved(self):
        self.refresh_sources()
        self.update_status_hint()

    def update_status_hint(self):
        missing = sorted({KEY_INFO[k][0] for _, _, k in SOURCES if key_missing(k)})
        if missing:
            self.status.set("Enter a topic and press Search. Add free keys under API Keys to enable: "
                            + ", ".join(missing) + ".")
        else:
            self.status.set("All sources enabled. Enter a topic and press Search. "
                            "Click a column heading to sort it; right-click a row to copy its link.")

    # --- searching ---

    def start_search(self):
        q = self.query.get().strip()
        if not q:
            return
        try:
            ymin, ymax = int(self.ymin.get()), int(self.ymax.get())
            if ymin > ymax:
                raise ValueError
        except ValueError:
            messagebox.showerror("Years", "Years must be whole numbers, with 'from' not after 'to'.")
            return
        chosen = [(name, fn) for name, fn, key_name in SOURCES
                  if self.src[name][1].get() and not key_missing(key_name)]
        if not chosen:
            messagebox.showerror("Sources", "Select at least one source.")
            return

        self.search_id += 1
        sid = self.search_id
        self.tree.delete(*self.tree.get_children())
        self.results, self.shown = [], []
        self.status.set(f"Searching {len(chosen)} sources...")
        threading.Thread(target=self._worker, args=(sid, q, ymin, ymax, chosen), daemon=True).start()

    def _worker(self, sid, q, ymin, ymax, chosen):
        results, errors, done = [], [], 0
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futures = {ex.submit(fn, q, ymin, ymax): name for name, fn in chosen}
            for fut in as_completed(futures):
                done += 1
                try:
                    results.extend(fut.result())
                except Exception as e:
                    errors.append(f"{futures[fut]} ({e.__class__.__name__})")
                self.root.after(0, self._progress, sid, done, len(chosen))
        self.root.after(0, self._done, sid, results, errors)

    def _progress(self, sid, done, total):
        if sid == self.search_id:
            self.status.set(f"Searching... {done} of {total} sources finished.")

    def _done(self, sid, results, errors):
        if sid != self.search_id:
            return  # a newer search has started; discard these results
        self.results = merge_duplicates(results)
        self.refresh_table()
        msg = f"{len(self.results)} unique results from {len(results)} records."
        if errors:
            msg += "  Could not reach: " + "; ".join(sorted(errors))
        self.status.set(msg)

    # --- sorting ---

    def preset_selected(self):
        self.sort_col = None
        self.refresh_table()

    def sort_by(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, False
        self.sort.set("Custom")
        self.refresh_table()

    def refresh_table(self):
        items = list(self.results)
        if self.sort_col:
            items = sort_rows(items, self.sort_col, self.sort_rev)
        else:
            mode = self.sort.get()
            if mode == "Least-read first":
                items = sort_rows(items, "readers")
            elif mode == "Oldest first":
                items = sort_rows(items, "year")
            elif mode == "Newest first":
                items = sort_rows(items, "year", reverse=True)
        self.shown = items
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(items):
            self.tree.insert("", "end", iid=str(i), values=(
                r["title"], r["authors"], r["year"] or "?", r["source"],
                "?" if r["readers"] is None else r["readers"],
            ))

    # --- actions ---

    def selected_row(self):
        sel = self.tree.selection()
        return self.shown[int(sel[0])] if sel else None

    def open_selected(self, _event=None):
        row = self.selected_row()
        if row and row["url"]:
            webbrowser.open(row["url"])

    def show_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.tree.selection_set(iid)
            self.menu.tk_popup(event.x_root, event.y_root)

    def copy_link(self):
        row = self.selected_row()
        if row and row["url"]:
            self.root.clipboard_clear()
            self.root.clipboard_append(row["url"])
            self.status.set("Link copied to clipboard.")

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
        fields = ["title", "authors", "year", "source", "readers", "url"]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.shown)
        self.status.set(f"Saved {len(self.shown)} rows to {path}")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
