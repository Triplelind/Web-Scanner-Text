"""Search public collections and label each result by the evidence available."""

import html
import json
import random
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from http.client import HTTPException
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from defusedxml import ElementTree as SafeET

from api_keys import KEY_INFO
from collection_config import COLLECTIONS

SOURCES = {key: (collection.label, collection.description) for key, collection in COLLECTIONS.items()}
LANGUAGES = {
    "en": "English", "fr": "French", "es": "Spanish", "de": "German",
    "it": "Italian", "pt": "Portuguese", "ru": "Russian", "ar": "Arabic",
    "nl": "Dutch", "pl": "Polish",
}
TEXT_SOURCES = {key for key, collection in COLLECTIONS.items() if collection.supports_exact}
ORDERS = {"evidence": "Best evidence", "rare": "Fewest downloads", "oldest": "Oldest first"}
STOP = set("about after again also among and are because been before being between both but can could did does each first from had has have here how into its just like many may more most much must not now one only other our out over said some than that the their them then there these they this those through time under upon very was were what when where which while who will with would you your aan bij dat dee den der des die dit een het met naar niet onder ook over uit van voor was wij zijn les des une dans avec par pour sur sans sont que qui aux der die das ein und mit von für los las una del con para por los".split())
WORD = re.compile(r"[^\W_]+", re.UNICODE)
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}\Z")
YEAR = re.compile(r"(?<!\d)(1\d{3}|20\d{2})(?!\d)")
LIMIT = 10
MAX_OCR = 2_000_000
MAX_EXCERPT = 650
MAX_SCANS = 5
MAX_ARCHIVE_PAGES = 100
AGENT = "WebScannerText/1.0 (https://github.com/Triplelind/Web-Scanner-Text)"


def word_spans(value):
    """Yield word offsets, keeping combining marks attached to their letters."""
    end = 0
    for match in WORD.finditer(value):
        start = match.start()
        if start < end:
            continue
        end = match.end()
        while end < len(value) and unicodedata.category(value[end]).startswith("M"):
            end += 1
            following = WORD.match(value, end)
            if following:
                end = following.end()
        yield start, end


def tokens(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return [value[start:end] for start, end in word_spans(value)]


def keywords(value):
    weighted = {}
    value = unicodedata.normalize("NFC", value)
    for start, end in word_spans(value):
        original = value[start:end]
        parts = tokens(original)
        if not parts:
            continue
        word = parts[0]
        if len(word) < 3 or word in STOP or word.isdecimal():
            continue
        weighted[word] = weighted.get(word, 0) + (3 if original[:1].isupper() else 1)
    return sorted(weighted, key=lambda w: (-weighted[w], -len(w)))[:6]


class Snippet(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    parser = Snippet()
    parser.feed(value)
    parser.close()
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def excerpt(text, query, terms=()):
    # Keep source spelling and punctuation in the excerpt. Treat line wrap
    # hyphenation as one word and normalize punctuation/spacing for matching.
    text = re.sub(r"(?<=\w)[-\u00ad][ \t]*\r?\n[ \t]*(?=\w)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    matches = list(word_spans(text))
    words = [unicodedata.normalize("NFKC", text[start:end]).casefold() for start, end in matches]
    target = tokens(query)
    for i, word in enumerate(words):
        if target and word == target[0] and words[i:i + len(target)] == target:
            start = matches[i][0]
            end = matches[i + len(target) - 1][1]
            if end - start > MAX_EXCERPT:
                continue
            left = max(0, start - 65, end - MAX_EXCERPT)
            return text[left:min(end + 100, left + MAX_EXCERPT)].strip(), True
    if terms:
        wanted = set(terms)
        positions = [i for i, word in enumerate(words) if word in wanted]
        if len({words[i] for i in positions}) >= min(2, len(wanted)):
            best_score, best_excerpt = 0, ""
            for position in positions:
                first = max(0, position - 12)
                last = min(len(matches) - 1, position + 24)
                found = set(words[first:last + 1]) & wanted
                if len(found) <= best_score:
                    continue
                start = matches[first][0]
                end = min(matches[last][1], start + 480)
                if matches[last][1] > end:
                    # Count only complete matching words that fit in the visible excerpt.
                    found = {words[i] for i in range(first, last + 1)
                             if matches[i][1] <= end and words[i] in wanted}
                if len(found) > best_score:
                    best_score, best_excerpt = len(found), text[start:end]
                if best_score == len(wanted):
                    break
            if best_score >= min(2, len(wanted)):
                return best_excerpt, False
    return "", False


def read(url, cap, timeout=5):
    req = Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
    for attempt in range(2):
        try:
            with closing(urlopen(req, timeout=timeout)) as response:
                data = response.read(cap + 1)
            if len(data) > cap:
                raise ValueError("Provider response exceeds size limit")
            return data
        except HTTPError as exc:
            exc.close()
            if attempt or exc.code not in (500, 502, 503, 504) or exc.headers.get("Retry-After"):
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt:
                raise
        except HTTPException as exc:
            if attempt:
                raise OSError("The collection response was interrupted.") from exc
        time.sleep(0.35)


def get_json(url, params=(), *, timeout=5):
    return json.loads(read(url + ("?" + urlencode(params) if params else ""), 3_000_000, timeout=timeout))


CREDIT_LABELS = {
    "creators": "Creators", "contributors": "Contributors", "associated_names": "Associated names",
    "publisher": "Publisher", "held_by": "Held by",
}
# Older saved records placed each source's non-author credit in the author field.
LEGACY_CREDIT_FIELDS = {
    "archive": "creators", "europeana": "creators", "cleveland": "creators",
    "wellcome": "contributors", "smithsonian": "associated_names", "delpher": "publisher",
    "nationalarchives": "held_by",
}


def record_credits(record):
    """Read credits from current and older saved records without rewriting them."""
    credits = {}
    for field in ("author", *CREDIT_LABELS):
        value = record.get(field, "")
        credits[field] = value if isinstance(value, str) else ""
    legacy_field = LEGACY_CREDIT_FIELDS.get(record.get("source"))
    if legacy_field and legacy_field not in record:
        credits[legacy_field], credits["author"] = credits["author"], ""
    return credits


def row(source, id_, title, url, kind="catalog", author="", year=None, snippet="", terms=(),
        evidence_url="", downloads=None, *, creators=None, contributors=None, associated_names=None,
        publisher=None, held_by=None):
    credits = {key: value for key, value in (("creators", creators), ("contributors", contributors),
               ("associated_names", associated_names), ("publisher", publisher), ("held_by", held_by))
               if value is not None}
    matches = sorted(set(terms) & set(tokens(f"{title} {author} {snippet} {' '.join(credits.values())}")))
    return dict(id=f"{source}:{id_}", source=source, title=html.unescape(str(title or "Untitled"))[:500],
                url=url, kind=kind, author=author[:300], year=year, excerpt=snippet[:MAX_EXCERPT],
                terms=matches, evidence_url=evidence_url, downloads=downloads,
                **{key: value[:300] for key, value in credits.items()})


def extract_year(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    match = YEAR.search(str(value or ""))
    return int(match[0]) if match else None


def in_years(year, lo, hi):
    if year is None:
        return lo is None and hi is None
    return (lo is None or year >= lo) and (hi is None or year <= hi)


def wikisource(query, mode, terms, hint, lo, hi, language="en"):
    if mode == "exact":
        query = unicodedata.normalize("NFC", query)
        parts = []
        previous_end = 0
        for start, end in word_spans(query):
            separator = query[previous_end:start]
            if parts and separator in {"'", "’", "-"}:
                parts[-1] += separator + query[start:end]
            else:
                parts.append(query[start:end])
            previous_end = end
        search = '"' + " ".join(parts) + '"'
    elif mode == "related":
        search = " ".join(terms[:3])
    else:
        search = " ".join(tokens(query))
    if not search:
        return [], ""
    origin = f"https://{language}.wikisource.org"
    data = get_json(origin + "/w/api.php", {
        "action": "query", "list": "search", "format": "json", "srnamespace": "0",
        "srsearch": search, "srwhat": "text", "srprop": "snippet", "srlimit": LIMIT,
    })
    results = []
    if "query" not in data:
        raise ValueError("Wikisource returned no search payload")
    for item in data["query"].get("search", []):
        pageid = int(item["pageid"])
        snippet = plain(item.get("snippet", ""))
        match, exact = excerpt(snippet, query, terms)
        year_match = re.search(r"\((1\d{3}|20\d{2})\)", item["title"])
        year = int(year_match[1]) if year_match else None
        if not in_years(year, lo, hi) or (mode == "exact" and not exact):
            continue
        kind = "exact" if exact else "text" if match else "catalog"
        results.append(row("wikisource", f"{language}:{pageid}", item["title"], f"{origin}/?curid={pageid}",
                           kind, year=year, snippet=match or snippet, terms=terms))
    return results, ""


def archive_candidates(query, mode, terms, hint, lo, hi, order="evidence", journals_only=False, page=1):
    subject = " ".join(tokens(hint or query)) if hint or mode == "topic" else (" OR ".join(terms[:4]) or '"' + " ".join(tokens(query)) + '"')
    if not subject:
        return [], 0
    expression = f'({subject}) AND mediatype:texts'
    if hint:
        expression = f'title:"{subject}" AND mediatype:texts'
    if journals_only:
        expression += " AND collection:journals"
    if mode != "topic":
        expression += ' AND format:"DjVuTXT" AND NOT access-restricted-item:true'
    if lo is not None or hi is not None:
        expression += f" AND year:[{lo if lo is not None else '*'} TO {hi if hi is not None else '*'}]"
    params = [("q", expression), ("rows", str(MAX_SCANS if mode != "topic" else LIMIT)),
              ("page", str(page)), ("output", "json")]
    params += [("fl[]", field) for field in ("identifier", "title", "creator", "year", "downloads")]
    if order in {"rare", "oldest"}:
        params += [("sort[]", "downloads asc" if order == "rare" else "year asc")]
    params += [("sort[]", "identifier asc")]
    response = get_json("https://archive.org/advancedsearch.php", params)["response"]
    return response["docs"], int(response["numFound"])


def public_ocr(id_):
    metadata = get_json(f"https://archive.org/metadata/{quote(id_, safe='')}")
    if not isinstance(metadata, dict):
        return "", ""
    info = metadata.get("metadata", {})
    if not isinstance(info, dict) or any(
        str(info.get(key, "")).lower() in {"true", "1", "yes"}
        for key in ("access-restricted-item", "lending___is_lendable")
    ):
        return "", ""
    files = metadata.get("files")
    if not isinstance(files, list):
        return "", ""
    for file in files:
        if not isinstance(file, dict):
            continue
        name = file.get("name", "")
        if (file.get("format") == "DjVuTXT" and isinstance(name, str)
                and name.endswith("_djvu.txt") and IDENTIFIER.fullmatch(name)
                and str(file.get("private", "")).lower() not in {"true", "1", "yes"}
                and str(file.get("size", "")).isdigit() and 0 < int(file["size"]) <= MAX_OCR):
            url = f"https://archive.org/download/{quote(id_, safe='')}/{quote(name, safe='')}"
            return read(url, MAX_OCR, timeout=8).decode("utf-8", errors="replace"), url
    return "", ""


def try_ocr(id_):
    try:
        return public_ocr(id_)
    except (OSError, ValueError, KeyError, TypeError):
        return "", ""


def verify_archive_passage(record, phrase):
    """Check one Archive item's public OCR using the exact-search rules."""
    phrase = validate({"query": phrase, "mode": "exact", "sources": ["archive"]})[0]
    record_id = record.get("id") if isinstance(record, dict) else None
    if (not isinstance(record, dict) or record.get("source") != "archive"
            or not isinstance(record_id, str) or not record_id.startswith("archive:")
            or not IDENTIFIER.fullmatch(record_id[len("archive:"):])):
        raise ValueError("Choose a valid Internet Archive record.")
    try:
        text, url = public_ocr(record_id[len("archive:"):])
    except (OSError, ValueError, KeyError, TypeError):
        text, url = "", ""
    if not text:
        return {"status": "unavailable", "excerpt": "", "evidence_url": ""}
    snippet, exact = excerpt(text, phrase)
    return {"status": "found" if exact else "not_found", "excerpt": snippet,
            "evidence_url": url}


def archive(query, mode, terms, hint, lo, hi, order="evidence", journals_only=False, page=1):
    candidates, total = archive_candidates(query, mode, terms, hint, lo, hi, order, journals_only, page)
    selected = [(item, item["identifier"], extract_year(item.get("year"))) for item in candidates
                if IDENTIFIER.fullmatch(str(item.get("identifier", "")))
                and in_years(extract_year(item.get("year")), lo, hi)]
    scanned, unavailable, results = 0, 0, []

    def collect(ocr):
        nonlocal scanned, unavailable
        for (item, id_, year), (text, evidence) in zip(selected, ocr):
            creator = item.get("creator") or ""
            if isinstance(creator, list):
                creator = ", ".join(str(c) for c in creator[:3])
            kind, snippet = "catalog", ""
            if mode != "topic":
                if text:
                    scanned += 1
                    snippet, exact = excerpt(text, query, terms if mode == "related" else ())
                    if snippet:
                        kind = "exact" if exact else "text"
                else:
                    unavailable += 1
                if mode == "exact" and kind != "exact":
                    continue
            downloads = item.get("downloads")
            if type(downloads) is not int or downloads < 0:
                downloads = None
            results.append(row("archive", id_, item.get("title"), f"https://archive.org/details/{id_}",
                               kind, "", year, snippet, terms, evidence if snippet else "", downloads,
                               creators=str(creator)))
    if mode != "topic" and selected:
        with ThreadPoolExecutor(max_workers=2) as pool:
            collect(pool.map(try_ocr, (id_ for _, id_, _ in selected)))
    else:
        collect(("", "") for _ in selected)
    size = LIMIT if mode == "topic" else MAX_SCANS
    start = (page - 1) * size
    if candidates:
        note = f"Candidates {start + 1}–{start + len(candidates)} of {total} catalog matches."
    else:
        note = "No further catalog candidates."
    if mode != "topic":
        note += f" Read public OCR for {scanned} of {len(candidates)} in this batch."
    if unavailable:
        note += f" {unavailable} could not be scanned."
    next_page = page + 1 if candidates and start + len(candidates) < total and page < MAX_ARCHIVE_PAGES else None
    if page == MAX_ARCHIVE_PAGES and start + len(candidates) < total:
        note += f" Only the first {MAX_ARCHIVE_PAGES} batches are available; narrow the query to reach other candidates."
    return results, note, next_page


URN = re.compile(r"[A-Za-z0-9]+:[A-Za-z0-9]+:mpeg21:[Aa][0-9]+(?=:ocr$)")


def xml_read(url):
    data = read(url, 1_000_000, timeout=8)
    return SafeET.fromstring(data, forbid_dtd=True)


def delpher(query, mode, terms, hint, lo, hi, order="evidence"):
    """Query the KB's indexed newspaper articles and confirm against article OCR."""
    lookup = tokens(query) if mode == "exact" else terms[:2] or tokens(query)[:3]
    if not lookup:
        return [], ""
    relation = "adj" if mode == "exact" else "all"
    search = f'(ocr {relation} "{" ".join(lookup)}")'
    if hint:
        search += ' AND (ocr all "' + " ".join(tokens(hint)) + '")'
    if (lo is not None or hi is not None) and (hi is None or hi >= 1):
        search += f' AND (date within "{max(1, lo or 1):04d}-01-01 {hi or 2100:04d}-12-31")'
    limit = LIMIT if mode != "topic" else 5
    params = {"version": "1.2", "operation": "searchRetrieve", "x-collection": "DDD_artikel",
              "maximumRecords": limit, "query": search, "recordSchema": "dc"}
    endpoint = "https://jsru.kb.nl/sru/sru?"
    index = xml_read(endpoint + urlencode(params))
    if index.find(".//{*}numberOfRecords") is None:
        raise ValueError("Delpher returned no search payload")
    candidates = []
    for record in index.findall(".//{*}recordData"):
        year = extract_year(record.findtext("{*}date"))
        match = URN.search(record.findtext("{*}identifier") or "")
        if match and in_years(year, lo, hi):
            candidates.append((match[0], year, record.findtext("{*}title"), record.findtext("{*}publisher") or ""))
    if order == "oldest":
        candidates.sort(key=lambda item: item[1] if item[1] is not None else 10000)

    def scan(candidate):
        urn, year, title, publisher = candidate
        encoded = quote(urn, safe=":")
        evidence = "https://resolver.kb.nl/resolve?urn=" + encoded + ":ocr"
        url = "https://www.delpher.nl/nl/kranten/view?identifier=" + encoded
        try:
            root = xml_read(evidence)
            text = "\n".join("".join(p.itertext()) for p in root.findall(".//{*}p"))
        except (OSError, ValueError, ET.ParseError):
            text = ""
        snippet, exact = excerpt(text, query, terms)
        if mode == "exact" and not exact:
            return None, bool(text)
        return row("delpher", urn, title, url, "exact" if exact else "text" if snippet else "catalog",
                   "", year, snippet, terms, evidence if snippet else "", publisher=publisher), bool(text)

    with ThreadPoolExecutor(max_workers=3) as pool:
        checked = list(pool.map(scan, candidates))
    results = [r for r, _ in checked if r]
    return results, f"Read OCR for {sum(ok for _, ok in checked)} of {len(candidates)} candidate articles."


def openlibrary(query, mode, terms, hint, lo, hi):
    lookup = hint or (query if mode == "topic" else " ".join(terms[:3]))
    if not lookup:
        return [], ""
    search = " ".join(tokens(lookup))
    if lo is not None or hi is not None:
        search += f" first_publish_year:[{lo if lo is not None else '*'} TO {hi if hi is not None else '*'}]"
    data = get_json("https://openlibrary.org/search.json", {
        "q": search, "limit": LIMIT,
        "fields": "key,title,author_name,first_publish_year",
    })
    results = []
    for item in data["docs"]:
        key = item.get("key", "")
        year = extract_year(item.get("first_publish_year"))
        if re.fullmatch(r"/works/OL\d+W", key) and in_years(year, lo, hi):
            results.append(row("openlibrary", key, item.get("title"), "https://openlibrary.org" + key,
                               author=", ".join(item.get("author_name") or []), year=year, terms=terms))
    count = data.get("numFound")
    note = f"Reviewed the first {len(data['docs'])} of {count} catalog matches." if type(count) is int and count >= 0 else (
        f"Reviewed the first {len(data['docs'])} returned catalog records."
    )
    return results, note


def wellcome_year(production):
    """Return a year only when the catalog gives one unambiguous production year."""
    years = set()
    for event in production:
        for date in event.get("dates", []):
            years.update(int(year) for year in YEAR.findall(str(date.get("label", ""))))
    return next(iter(years)) if len(years) == 1 else None


def wellcome(query, mode, terms, hint, lo, hi):
    """Search library and archive descriptions; these are catalog leads."""
    lookup = hint or (query if mode == "topic" else " ".join(terms[:3]))
    if not lookup:
        return [], ""
    if hi is not None and hi < 1:
        return [], "No dates in the selected range can be searched in this catalog."

    params = {"query": lookup, "pageSize": 50, "include": "production,contributors"}
    if lo is not None and lo > 0:
        params["production.dates.from"] = f"{lo:04d}-01-01"
    if hi is not None:
        params["production.dates.to"] = f"{hi:04d}-12-31"
    data = get_json("https://api.wellcomecollection.org/catalogue/v2/works", params)

    results = []
    for work in data["results"]:
        work_id = work.get("id", "")
        if not isinstance(work_id, str) or not re.fullmatch(r"[a-z0-9]{8}", work_id):
            continue
        year = wellcome_year(work.get("production") or [])
        if not in_years(year, lo, hi):
            continue
        contributors = [c.get("agent", {}).get("label", "") for c in work.get("contributors") or []]
        contributors = ", ".join(name for name in contributors if name)
        results.append(row("wellcome", work_id, work.get("title"),
                           f"https://wellcomecollection.org/works/{work_id}",
                           contributors=contributors, year=year, terms=terms))
    return results, f"Reviewed the first {len(data['results'])} of {data['totalResults']} catalog matches."



def catalog_query(query, mode, terms, hint):
    return hint or (query if mode == "topic" else " ".join(terms[:3]))


def check_api_key(source, key):
    """Check a key against its provider without exposing it in a result or error."""
    if source == "smithsonian":
        data = get_json("https://api.si.edu/openaccess/api/v1.0/search",
                        {"q": "history", "rows": 1, "api_key": key})
        if data.get("status") != 200 or not isinstance(data.get("response"), dict):
            raise ValueError("Provider returned an unexpected response")
    elif source == "europeana":
        data = get_json("https://api.europeana.eu/record/v2/search.json",
                        {"query": "history", "rows": 1, "wskey": key})
        if data.get("success") is not True:
            raise ValueError("Provider returned an unexpected response")
    else:
        raise ValueError("Unsupported provider")


def loc_catalog(source, query, mode, terms, hint, lo, hi):
    """Search Library of Congress catalog descriptions, not verified text."""
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    collection = "books" if source == "loc" else "manuscripts"
    data = get_json(f"https://www.loc.gov/{collection}/", {"fo": "json", "q": " ".join(tokens(lookup)), "c": 50}, timeout=12)
    results = []
    for item in data["results"]:
        record_id = item.get("id", "")
        match = re.fullmatch(r"https?://(?:www\.)?loc\.gov/item/([A-Za-z0-9_.-]+)/?", record_id) if isinstance(record_id, str) else None
        if not match:
            continue
        dates = item.get("dates") or [item.get("date", "")]
        years = {int(year) for date in dates for year in YEAR.findall(str(date))}
        year = next(iter(years)) if len(years) == 1 else None
        if not in_years(year, lo, hi):
            continue
        names = item.get("contributor") or []
        names = ", ".join(str(name) for name in names[:3]) if isinstance(names, list) else str(names)
        descriptions = item.get("description") or []
        description = plain(str(descriptions[0])) if isinstance(descriptions, list) and descriptions else ""
        results.append(row(source, match[1], item.get("title"), f"https://www.loc.gov/item/{match[1]}/",
                           contributors=names, year=year, snippet=description, terms=terms))
    return results, f"Reviewed the first {len(data['results'])} of {data['pagination']['total']} {collection} catalog matches."


def loc(query, mode, terms, hint, lo, hi):
    return loc_catalog("loc", query, mode, terms, hint, lo, hi)


def locmanuscripts(query, mode, terms, hint, lo, hi):
    return loc_catalog("locmanuscripts", query, mode, terms, hint, lo, hi)


def europepmc(query, mode, terms, hint, lo, hi):
    """Search biomedical literature descriptions; full text is not verified."""
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    if hi is not None and hi < 1:
        return [], "No dates in the selected range can be searched in this catalog."
    search = " ".join(tokens(lookup))
    if lo is not None or hi is not None:
        search += f" FIRST_PDATE:[{max(1, lo or 1):04d}-01-01 TO {hi or 2100:04d}-12-31]"
    data = get_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                    {"query": search, "format": "json", "resultType": "lite", "pageSize": 50}, timeout=12)
    results = []
    items = data["resultList"]["result"]
    for item in items:
        source, article_id = item.get("source", ""), item.get("id", "")
        if not isinstance(source, str) or not re.fullmatch(r"[A-Z]+", source):
            continue
        if not isinstance(article_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", article_id):
            continue
        year = extract_year(item.get("firstPublicationDate") or item.get("pubYear"))
        if not in_years(year, lo, hi):
            continue
        results.append(row("europepmc", f"{source}:{article_id}", item.get("title"),
                           f"https://europepmc.org/article/{source}/{article_id}",
                           author=str(item.get("authorString") or ""), year=year, terms=terms))
    return results, f"Reviewed the first {len(items)} of {data['hitCount']} literature catalog matches."


def crossref(query, mode, terms, hint, lo, hi):
    """Find scholarly metadata; a DOI does not guarantee readable full text."""
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    if hi is not None and hi < 1:
        return [], "No dates in the selected range can be searched in this catalog."
    params = {"query.bibliographic": lookup, "rows": 50}
    filters = []
    if lo is not None and lo > 0:
        filters.append(f"from-pub-date:{lo:04d}-01-01")
    if hi is not None:
        filters.append(f"until-pub-date:{hi:04d}-12-31")
    if filters:
        params["filter"] = ",".join(filters)
    message = get_json("https://api.crossref.org/works", params, timeout=12)["message"]
    items = message["items"]
    results = []
    for item in items:
        doi = item.get("DOI")
        if not isinstance(doi, str) or not re.fullmatch(r"10\.\d{4,9}/[^\s\x00-\x1f\x7f]+", doi, re.IGNORECASE):
            continue
        parts = (item.get("issued") or {}).get("date-parts") or [[]]
        date = parts[0] if isinstance(parts, list) and parts else []
        year = date[0] if isinstance(date, list) and date and type(date[0]) is int else None
        if not in_years(year, lo, hi):
            continue
        titles = item.get("title") or []
        title = titles[0] if isinstance(titles, list) and titles else "Untitled"
        authors = item.get("author") or []
        names = [" ".join(str(person.get(k) or "") for k in ("given", "family")).strip()
                 or str(person.get("name") or "").strip()
                 for person in authors if isinstance(person, dict)] if isinstance(authors, list) else []
        results.append(row("crossref", doi, title, "https://doi.org/" + quote(doi, safe="/"),
                           author=", ".join(name for name in names if name), year=year,
                           publisher=str(item.get("publisher") or ""), terms=terms))
    return results, f"Reviewed the first {len(items)} of {message['total-results']} scholarly catalog matches."


def artic(query, mode, terms, hint, lo, hi):
    """Find museum records, including manuscript leaves and printed books."""
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    data = get_json("https://api.artic.edu/api/v1/artworks/search", {
        "q": lookup, "limit": 50, "fields": "id,title,date_start,date_end,artist_title,artist_display",
    }, timeout=12)
    results = []
    for item in data["data"]:
        object_id = item.get("id")
        if type(object_id) is not int or object_id <= 0:
            continue
        start, end = item.get("date_start"), item.get("date_end")
        year = start if type(start) is int and start != 0 else None
        if not in_years(year, lo, hi):
            continue
        dates = f"Date range: {start}–{end}" if year is not None and type(end) is int and end != start else ""
        display = item.get("artist_display")
        attribution = "Artist display: " + " ".join(display.split()) if isinstance(display, str) and display.strip() else ""
        creator = item.get("artist_title")
        results.append(row("artic", object_id, item.get("title"),
                           f"https://www.artic.edu/artworks/{object_id}", year=year,
                           creators=creator if isinstance(creator, str) else "",
                           snippet="\n".join(value for value in (dates, attribution) if value), terms=terms))
    return results, f"Reviewed the first {len(data['data'])} returned museum catalog records."


def nationalarchives(query, mode, terms, hint, lo, hi):
    """Search Discovery catalog descriptions, including other UK archives."""
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    data = get_json("https://discovery.nationalarchives.gov.uk/API/search/records", {
        "sps.searchQuery": lookup, "sps.resultsPageSize": 50,
    })
    results = []
    for record in data["records"]:
        record_id = record.get("id", "")
        if not isinstance(record_id, str) or not re.fullmatch(r"[A-Za-z0-9-]+", record_id):
            continue
        # Discovery's start date is the beginning of the record's date range.
        year = extract_year(record.get("startDate") or record.get("coveringDates"))
        if not in_years(year, lo, hi):
            continue
        holders = record.get("heldBy") or []
        holder = ", ".join(str(name) for name in holders[:3]) if isinstance(holders, list) else str(holders)
        dates = str(record.get("coveringDates") or "")
        details = f"Dates: {dates}" if dates else ""
        results.append(row("nationalarchives", record_id, plain(record.get("title") or ""),
                           f"https://discovery.nationalarchives.gov.uk/details/r/{record_id}",
                           held_by=holder, year=year, snippet=details, terms=terms))
    return results, f"Reviewed the first {len(data['records'])} of {data['count']} catalog matches."


def smithsonian(query, mode, terms, hint, lo, hi, api_key):
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    data = get_json("https://api.si.edu/openaccess/api/v1.0/search", {
        "q": " ".join(tokens(lookup)), "rows": 50, "api_key": api_key,
    })
    response = data["response"]
    results = []
    for item in response["rows"]:
        content = item.get("content") or {}
        free = content.get("freetext") or {}
        descriptive = content.get("descriptiveNonRepeating") or {}
        record_id = descriptive.get("record_ID", "")
        if not isinstance(record_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", record_id):
            continue
        years = {int(year) for date in free.get("date") or []
                 for year in YEAR.findall(str(date.get("content", "")))}
        year = next(iter(years)) if len(years) == 1 else None
        if not in_years(year, lo, hi):
            continue
        names = ", ".join(str(person.get("content", "")) for person in free.get("name") or [])
        results.append(row("smithsonian", record_id, item.get("title"),
                           f"https://www.si.edu/object/{record_id}", associated_names=names, year=year, terms=terms))
    return results, f"Reviewed the first {len(response['rows'])} of {response['rowCount']} catalog matches."


def europeana(query, mode, terms, hint, lo, hi, api_key):
    lookup = catalog_query(query, mode, terms, hint)
    if not lookup:
        return [], ""
    params = {"query": " ".join(tokens(lookup)), "rows": 50, "wskey": api_key}
    if lo is not None or hi is not None:
        params["qf"] = f"YEAR:[{lo if lo is not None else '*'} TO {hi if hi is not None else '*'}]"
    data = get_json("https://api.europeana.eu/record/v2/search.json", params)
    if not data.get("success"):
        raise ValueError("Europeana did not accept the request")
    results = []
    for item in data.get("items", []):
        item_id = item.get("id", "")
        if not isinstance(item_id, str) or not re.fullmatch(r"/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", item_id):
            continue
        years = {int(year) for date in item.get("year") or [] for year in YEAR.findall(str(date))}
        year = next(iter(years)) if len(years) == 1 else None
        if not in_years(year, lo, hi):
            continue
        titles = item.get("title") or []
        creators = item.get("dcCreator") or []
        title = titles[0] if titles else "Untitled"
        results.append(row("europeana", item_id, title, "https://www.europeana.eu/item" + item_id,
                           creators=", ".join(creators[:3]), year=year, terms=terms))
    return results, f"Reviewed the first {len(data.get('items', []))} of {data['totalResults']} catalog matches."


def cleveland(query, mode, terms, hint, lo, hi):
    lookup = hint or (query if mode == "topic" else " ".join(terms[:2]))
    if not lookup:
        return [], ""
    data = get_json("https://openaccess-api.clevelandart.org/api/artworks/", {"q": lookup, "limit": LIMIT})
    results = []
    for item in data["data"]:
        year = extract_year(item.get("creation_date_earliest"))
        if not in_years(year, lo, hi):
            continue
        id_ = int(item["id"])
        url = item.get("url", "")
        if not re.fullmatch(r"https://(?:www\.)?clevelandart\.org/art/[A-Za-z0-9.\-]+/?", url):
            url = f"https://openaccess-api.clevelandart.org/api/artworks/{id_}"
        creators = ", ".join(c.get("description", "") for c in item.get("creators") or [])
        description = plain(item.get("wall_description") or item.get("description") or "")[:480]
        results.append(row("cleveland", id_, item.get("title"), url, creators=creators, year=year,
                           snippet=description, terms=terms))
    return results, ""


PROVIDERS = dict(wikisource=wikisource, archive=archive, delpher=delpher,
                 openlibrary=openlibrary, wellcome=wellcome, nationalarchives=nationalarchives,
                 smithsonian=smithsonian, europeana=europeana, cleveland=cleveland,
                 loc=loc, locmanuscripts=locmanuscripts, europepmc=europepmc,
                 crossref=crossref, artic=artic)


def validate(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a search request.")
    query, hint, mode = payload.get("query"), payload.get("hint", ""), payload.get("mode")
    if not isinstance(query, str) or not isinstance(hint, str) or not isinstance(mode, str) or mode not in {"exact", "related", "topic"}:
        raise ValueError("Choose a search mode and enter text.")
    query, hint = query.strip(), hint.strip()
    words = tokens(query)
    if not words:
        raise ValueError("Enter search text that includes a word or number.")
    if len(query) > 2500 or len(hint) > 150:
        raise ValueError("Enter up to 2,500 characters of search text and up to 150 for the title hint.")
    if mode == "exact" and (not 2 <= len(words) <= 24 or len(query) > 200):
        raise ValueError("For an exact search, enter a phrase of 2–24 words and at most 200 characters.")
    if mode == "topic" and len(query) > 200:
        raise ValueError("Enter a topic of 200 characters or fewer.")
    if mode == "related" and not (keywords(query) or keywords(hint)):
        raise ValueError("Add a distinctive word, name, or title to search for.")
    sources = payload.get("sources")
    if not isinstance(sources, list) or not 1 <= len(sources) <= len(SOURCES) or any(
        not isinstance(s, str) or s not in SOURCES for s in sources
    ):
        raise ValueError("Choose at least one available collection.")
    sources = list(dict.fromkeys(sources))
    if mode == "exact" and any(s not in TEXT_SOURCES for s in sources):
        raise ValueError("Exact search needs collections with document text.")
    lo, hi = payload.get("from_year"), payload.get("to_year")
    if any(y is not None and (type(y) is not int or not -9999 <= y <= 2100) for y in (lo, hi)):
        raise ValueError("Enter valid years between -9999 and 2100.")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("The start year must be before or equal to the end year.")
    language, translate = payload.get("language", "en"), payload.get("translate", False)
    if not isinstance(language, str) or language not in LANGUAGES or type(translate) is not bool:
        raise ValueError("Choose a supported search language.")
    translate = translate and language != "en"
    if translate and max(len(query.encode("utf-8")), len(hint.encode("utf-8"))) > 500:
        raise ValueError("For translation, choose a representative passage of up to 500 UTF-8 bytes.")
    order = payload.get("order", "evidence")
    if not isinstance(order, str) or order not in ORDERS:
        raise ValueError("Choose a supported result order.")
    journals_only = payload.get("journals_only", False)
    if type(journals_only) is not bool:
        raise ValueError("Choose whether to restrict Archive results to journals.")
    return query, mode, sources, hint, lo, hi, language, translate, order, journals_only


def translated_text(value, language):
    if not value:
        return ""
    try:
        data = get_json("https://api.mymemory.translated.net/get", {"q": value, "langpair": f"en|{language}"})
        if int(data["responseStatus"]) != 200 or data.get("quotaFinished"):
            raise ValueError
        text = html.unescape(data["responseData"]["translatedText"]).strip()
        if not text or len(text) > 2500:
            raise ValueError
        return text
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Translation unavailable. Try again later or turn translation off to search the text as entered.") from exc


def search(payload, api_keys=None, on_progress=None, on_partial=None):
    query, mode, sources, hint, lo, hi, language, translate, order, journals_only = validate(payload)
    api_keys = api_keys or {}
    missing = [SOURCES[source][0] for source in sources if source in KEY_INFO
               and (not isinstance(api_keys.get(source), str) or not api_keys[source].strip())]
    if missing:
        raise ValueError("Add an API key for: " + ", ".join(missing) + ".")
    if translate:
        query = translated_text(query, language)
        # A proper title often has a different name in the target language.
        hint = translated_text(hint, language)
    terms = keywords(query) or keywords(hint)
    results, reports = {}, {}
    continuation = None
    options = {"language": language, "order": order, "journals_only": journals_only}
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        futures = {}
        for source in sources:
            kwargs = {option: options[option] for option in COLLECTIONS[source].search_options}
            if source in KEY_INFO:
                kwargs["api_key"] = api_keys[source].strip()
            future = pool.submit(PROVIDERS[source], query, mode, terms, hint, lo, hi, **kwargs)
            futures[future] = source
        for future in as_completed(futures):
            source = futures[future]
            try:
                next_page = None
                if source == "archive":
                    rows, note, next_page = future.result()
                else:
                    rows, note = future.result()
                report = dict(status="ok", count=len(rows), note=note)
                batch = {}
                for item in rows:
                    item["language"] = language if "language" in COLLECTIONS[source].search_options else ""
                    if translate and item["kind"] == "exact":
                        item["kind"] = "translated"
                    if item["kind"] in {"exact", "translated"} and item["excerpt"]:
                        item["matched_phrase"] = query
                    strength = (weight(item), len(item["terms"]))
                    current = batch.get(item["id"], results.get(item["id"]))
                    if current is None or strength > (weight(current), len(current["terms"])):
                        batch[item["id"]] = item
                # Only publish results and pagination after the whole batch is processed.
                results.update(batch)
                reports[source] = report
                if next_page:
                    continuation = dict(query=query, mode=mode, terms=terms, hint=hint, lo=lo, hi=hi,
                                        order=order, journals_only=journals_only, page=next_page, translated=translate,
                                        visited=[1])
            except HTTPError as exc:
                exc.close()
                if source in KEY_INFO and exc.code in (401, 403):
                    note = "Check the API key in settings."
                elif exc.code == 429:
                    note = "Collection request limit reached. Try again later."
                else:
                    note = "Collection did not return a usable response. Try again later."
                reports[source] = dict(status="unavailable", count=0, note=note)
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError):
                reports[source] = dict(status="unavailable", count=0, note="Collection did not return a usable response. Try again later.")
            if on_progress:
                on_progress(len(reports), len(sources))
            if on_partial and any(report["status"] == "ok" for report in reports.values()):
                on_partial(dict(results=[dict(item) for item in order_results(results.values(), order)],
                                sources=[dict(id=s, **reports[s]) for s in sources if s in reports],
                                order=order, continuation=continuation,
                                language=language, translated_query=query if translate else ""))
    return dict(results=order_results(results.values(), order), sources=[dict(id=s, **reports[s]) for s in sources],
                terms=terms, language=language, translated_query=query if translate else "",
                order=order, continuation=continuation)


def continue_archive(continuation, explore=False):
    """Scan an unchecked batch using the original query and filters."""
    params = dict(continuation)
    translated = params.pop("translated")
    visited = set(params.pop("visited", range(1, params["page"])))
    total_pages = params.pop("total_pages", None)
    if explore:
        _, total = archive_candidates(params["query"], params["mode"], params["terms"], params["hint"],
                                      params["lo"], params["hi"], params["order"], params["journals_only"], 1)
        size = LIMIT if params["mode"] == "topic" else MAX_SCANS
        total_pages = min((total + size - 1) // size, MAX_ARCHIVE_PAGES)
        available = [page for page in range(1, total_pages + 1) if page not in visited]
        if not available:
            return dict(results=[], sources=[dict(id="archive", status="ok", count=0,
                        note="No unchecked Archive batches remain. Start a new search to explore again.")],
                        order=params["order"], continuation=None)
        params["page"] = random.choice(available)
    rows, note, next_page = archive(**params)
    visited.add(params["page"])
    if total_pages is not None:
        next_page = next((page for page in range(1, total_pages + 1) if page not in visited), None)
    if translated:
        for item in rows:
            if item["kind"] == "exact":
                item["kind"] = "translated"
    for item in rows:
        if item["kind"] in {"exact", "translated"} and item["excerpt"]:
            item["matched_phrase"] = params["query"]
    updated = dict(continuation, page=next_page, visited=sorted(visited)) if next_page else None
    if updated is not None and total_pages is not None:
        updated["total_pages"] = total_pages
    return dict(results=rows, sources=[dict(id="archive", status="ok", count=len(rows), note=note)],
                order=params["order"], continuation=updated)


def order_results(results, order):
    def rank(item):
        evidence = (-weight(item), -len(item["terms"]))
        tie = (item["title"].casefold(), item["id"])
        if order == "rare":
            value = item.get("downloads")
            return (value is None, value or 0, *evidence, *tie)
        if order == "oldest":
            value = item.get("year")
            return (value is None, value or 0, *evidence, *tie)
        return (*evidence, *tie)

    return sorted(results, key=rank)


def weight(item):
    return {"exact": 2, "translated": 2, "text": 1, "catalog": 0}[item["kind"]]
