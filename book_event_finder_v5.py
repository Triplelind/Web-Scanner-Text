"""
Book, Archive & Museum Event Finder (v5) - Python only

What's new in v5:
  * 4 more sources (Google Books, Wikisource, Gallica, Trove)
  * Batch search: run a whole list of topics from a .txt or .csv file
  * File menu (batch import, export, API keys, exit)
  * Topic column that shows which topic each result came from

Requires book_event_finder_v4.py in the same folder.

Run:  python book_event_finder_v5.py
"""

import csv
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import filedialog, messagebox

import book_event_finder_v4 as finder
from book_event_finder_v4 import make, parse_year, http_json, in_range, solr_safe


# ---------- helpers ----------

def http_bytes(url):
    """Like http_json, but returns raw bytes (for XML sources)."""
    last_error = None
    for attempt in range(finder.RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": finder.USER_AGENT})
            with urllib.request.urlopen(req, timeout=finder.TIMEOUT) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise
            last_error = e
        except (urllib.error.URLError, TimeoutError) as e:
            last_error = e
        time.sleep(1.5 * (attempt + 1))
    raise last_error


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def read_topics(path):
    """Read topics from a .txt (one per line) or .csv (first column). Skips blanks, comments and duplicates."""
    topics = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        if path.lower().endswith(".csv"):
            raw_lines = (row[0] for row in csv.reader(f) if row)
        else:
            raw_lines = f
        for raw in raw_lines:
            t = raw.strip()
            if not t or t.startswith("#") or t.lower() == "topic":
                continue
            if t not in topics:
                topics.append(t)
    return topics


# ---------- new sources ----------

def search_google_books(q, ymin, ymax, limit=40):
    params = {"q": q, "maxResults": min(limit, 40), "printType": "books"}
    key = finder.API_KEYS.get("google_books")  # optional; works without a key
    if key:
        params["key"] = key
    data = http_json("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params))
    out = []
    for item in data.get("items", []):
        info = item.get("volumeInfo", {})
        year = parse_year(info.get("publishedDate"))
        if in_range(year, ymin, ymax):
            out.append(make(info.get("title"), info.get("authors"), year, "Google Books",
                            info.get("ratingsCount"), info.get("infoLink")))
    return out


def search_wikisource(q, ymin, ymax, limit=40):
    params = {"action": "query", "list": "search", "srsearch": q, "srlimit": limit, "format": "json"}
    data = http_json("https://en.wikisource.org/w/api.php?" + urllib.parse.urlencode(params))
    out = []
    for hit in data.get("query", {}).get("search", []):
        snippet = re.sub(r"<[^>]+>", " ", hit.get("snippet", ""))
        year = parse_year(snippet)  # Wikisource has no structured date; use a year in the text if present
        if in_range(year, ymin, ymax):
            out.append(make(hit.get("title"), None, year, "Wikisource", None,
                            f"https://en.wikisource.org/?curid={hit.get('pageid')}"))
    return out


def search_gallica(q, ymin, ymax, limit=40):
    query = f'(gallica all "{solr_safe(q)}")'
    params = {"operation": "searchRetrieve", "version": "1.2", "query": query, "maximumRecords": limit}
    root = ET.fromstring(http_bytes("https://gallica.bnf.fr/SRU?" + urllib.parse.urlencode(params)))
    out = []
    for rec in root.iter():
        if local_name(rec.tag) != "recordData":
            continue
        fields, ids = {}, []
        for el in rec.iter():
            name = local_name(el.tag)
            if el.text and el.text.strip():
                if name == "identifier":
                    ids.append(el.text.strip())
                elif name in ("title", "creator", "date"):
                    fields.setdefault(name, el.text.strip())
        if "title" not in fields:
            continue
        year = parse_year(fields.get("date"))
        if in_range(year, ymin, ymax):
            url = next((i for i in ids if i.startswith("http")), "")
            out.append(make(fields["title"], fields.get("creator"), year, "Gallica (BnF)", None, url))
    return out


def search_trove(q, ymin, ymax, limit=40):
    params = {"q": q, "category": "book", "n": min(limit, 100),
              "encoding": "json", "key": finder.API_KEYS["trove"]}
    data = http_json("https://api.trove.nla.gov.au/v3/result?" + urllib.parse.urlencode(params))
    out = []
    for cat in data.get("category", []):
        for w in cat.get("records", {}).get("work", []):
            year = parse_year(w.get("issued"))
            if in_range(year, ymin, ymax):
                url = w.get("troveUrl") or f"https://trove.nla.gov.au/work/{w.get('id', '')}"
                out.append(make(w.get("title"), w.get("contributor"), year, "Trove (Australia)", None, url))
    return out


EXTRA_SOURCES = [
    ("Google Books", search_google_books, None),
    ("Wikisource", search_wikisource, None),
    ("Gallica (France)", search_gallica, None),
    ("Trove (Australia)", search_trove, "trove"),
]

# Register the new sources before the window is built, so their checkboxes appear.
finder.SOURCES.extend(EXTRA_SOURCES)
finder.KEY_INFO["trove"] = ("Trove (Australia)", "https://trove.nla.gov.au/about/create-something/using-api")
finder.API_KEYS.setdefault("trove", "")


# ---------- window ----------

class App(finder.App):
    COLUMNS = ("topic",) + finder.App.COLUMNS
    HEADINGS = {"topic": "Topic", **finder.App.HEADINGS}
    WIDTHS = {"topic": 170, **finder.App.WIDTHS}

    def __init__(self, root):
        super().__init__(root)
        menubar = tk.Menu(root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Batch search from file...", command=self.batch_from_file)
        file_menu.add_command(label="Export CSV...", command=self.export_csv)
        file_menu.add_separator()
        file_menu.add_command(label="API Keys...", command=self.open_keys)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)
        menubar.add_cascade(label="File", menu=file_menu)
        root.config(menu=menubar)

    def _selected_sources(self):
        return [(name, fn) for name, fn, key_name in finder.SOURCES
                if self.src[name][1].get() and not finder.key_missing(key_name)]

    def _read_years(self):
        try:
            ymin, ymax = int(self.ymin.get()), int(self.ymax.get())
            if ymin > ymax:
                raise ValueError
            return ymin, ymax
        except ValueError:
            messagebox.showerror("Years", "Years must be whole numbers, with 'from' not after 'to'.")
            return None

    def refresh_table(self):
        items = list(self.results)
        if self.sort_col:
            items = finder.sort_rows(items, self.sort_col, self.sort_rev)
        else:
            mode = self.sort.get()
            if mode == "Least-read first":
                items = finder.sort_rows(items, "readers")
            elif mode == "Oldest first":
                items = finder.sort_rows(items, "year")
            elif mode == "Newest first":
                items = finder.sort_rows(items, "year", reverse=True)
        self.shown = items
        current_topic = self.query.get().strip()
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(items):
            self.tree.insert("", "end", iid=str(i), values=(
                r.get("topic") or current_topic,
                r["title"], r["authors"], r["year"] or "?", r["source"],
                "?" if r["readers"] is None else r["readers"],
            ))

    # --- batch search ---

    def batch_from_file(self):
        path = filedialog.askopenfilename(
            title="Choose a list of topics",
            filetypes=[("Topic lists", "*.txt *.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            topics = read_topics(path)
        except (OSError, UnicodeDecodeError) as e:
            messagebox.showerror("Import failed", f"Could not read that file:\n{e}")
            return
        if not topics:
            messagebox.showinfo("Batch", "No topics were found in that file.")
            return
        if len(topics) > 200:
            messagebox.showerror("Batch", f"That file has {len(topics)} topics. "
                                          "Split it into files of 200 or fewer.")
            return
        years = self._read_years()
        if not years:
            return
        chosen = self._selected_sources()
        if not chosen:
            messagebox.showerror("Sources", "Select at least one source.")
            return
        if len(topics) > 25 and not messagebox.askyesno(
                "Batch", f"This runs {len(topics)} topics across {len(chosen)} sources and may take "
                         "several minutes. Continue?"):
            return

        self.search_id += 1
        sid = self.search_id
        self.results, self.shown = [], []
        self.tree.delete(*self.tree.get_children())
        self.status.set(f"Batch: 0 of {len(topics)} topics done...")
        threading.Thread(target=self._batch_worker,
                         args=(sid, topics, years[0], years[1], chosen), daemon=True).start()

    def _batch_worker(self, sid, topics, ymin, ymax, chosen):
        all_results, errors = [], set()
        for n, topic in enumerate(topics, 1):
            if sid != self.search_id:
                return  # a newer search started; stop quietly
            records = []
            with ThreadPoolExecutor(max_workers=finder.MAX_WORKERS) as ex:
                futures = {ex.submit(fn, topic, ymin, ymax): name for name, fn in chosen}
                for fut in as_completed(futures):
                    try:
                        records.extend(fut.result())
                    except Exception:
                        errors.add(futures[fut])
            for r in finder.merge_duplicates(records):
                r["topic"] = topic
                all_results.append(r)
            self.root.after(0, self._batch_progress, sid, n, len(topics))
        self.root.after(0, self._batch_done, sid, all_results, errors)

    def _batch_progress(self, sid, n, total):
        if sid == self.search_id:
            self.status.set(f"Batch: {n} of {total} topics done...")

    def _batch_done(self, sid, results, errors):
        if sid != self.search_id:
            return
        self.results = results
        self.refresh_table()
        msg = f"{len(results)} results across the batch."
        if errors:
            msg += "  Could not reach: " + ", ".join(sorted(errors))
        self.status.set(msg)

    # --- export with topic column ---

    def export_csv(self):
        if not self.shown:
            messagebox.showinfo("Export", "Nothing to export yet.")
            return
        from tkinter import filedialog as fd
        path = fd.asksaveasfilename(defaultextension=".csv",
                                    filetypes=[("CSV file", "*.csv")],
                                    initialfile="results.csv")
        if not path:
            return
        fields = ["topic", "title", "authors", "year", "source", "readers", "url"]
        current_topic = self.query.get().strip()
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for r in self.shown:
                w.writerow(dict(r, topic=r.get("topic") or current_topic))
        self.status.set(f"Saved {len(self.shown)} rows to {path}")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
