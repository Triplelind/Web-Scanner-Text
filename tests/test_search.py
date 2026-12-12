import io
from http.client import IncompleteRead
from urllib.error import HTTPError
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock, patch

import search_engine as engine


class SearchTests(unittest.TestCase):
    def payload(self, **overrides):
        return {"query": "a fire in London", "mode": "exact", "sources": ["wikisource"], **overrides}

    def test_xml_parser_rejects_doctypes_in_utf8_and_utf16(self):
        document = '<!DOCTYPE x [<!ENTITY word "altered">]><x>&word;</x>'
        for encoding in ("utf-8", "utf-16"):
            with self.subTest(encoding=encoding), patch.object(engine, "read", return_value=document.encode(encoding)):
                with self.assertRaises(ValueError):
                    engine.xml_read("https://example.org/test")
        with patch.object(engine, "read", return_value="<x>original</x>".encode("utf-16")):
            self.assertEqual(engine.xml_read("https://example.org/test").text, "original")

    def test_crossref_labels_catalog_leads_and_applies_record_years(self):
        legacy_doi = "10.1002/(SICI)1521-3951(199911)216:1<135::AID-PSSB135>3.0.CO;2-#"
        records = {"message": {"total-results": 4, "items": [
            {"DOI": "10.1234/test(1)", "title": ["Solar eclipse"], "issued": {"date-parts": [[1880]]},
             "author": [{"given": "Ada", "family": "Example"}, {"name": "Example Society"}],
             "publisher": "Journal"},
            {"DOI": "10.1234/new", "title": ["Modern"], "issued": {"date-parts": [[2026]]}},
            {"DOI": "https://bad.example/", "title": ["Invalid"], "issued": {"date-parts": [[1880]]}},
            {"DOI": legacy_doi, "title": ["Legacy identifier"], "issued": {"date-parts": [[1890]]}},
        ]}}
        with patch.object(engine, "get_json", return_value=records) as fetch:
            data = engine.search(self.payload(mode="topic", query="solar eclipse", sources=["crossref"], to_year=1899))
        self.assertEqual(len(data["results"]), 2)
        by_id = {record["id"]: record for record in data["results"]}
        result = by_id["crossref:10.1234/test(1)"]
        self.assertEqual((result["kind"], result["year"], result["author"]),
                         ("catalog", 1880, "Ada Example, Example Society"))
        self.assertEqual(result["url"], "https://doi.org/10.1234/test%281%29")
        self.assertEqual(result["publisher"], "Journal")
        legacy_url = by_id["crossref:" + legacy_doi]["url"]
        self.assertIn("%3C135%3A%3AAID-PSSB135%3E", legacy_url)
        self.assertTrue(legacy_url.endswith("%23"))
        self.assertIn("until-pub-date:1899-12-31", fetch.call_args.args[1]["filter"])

    def test_art_institute_records_show_date_range_and_exclude_unknown_dates(self):
        records = {"data": [
            {"id": 1, "title": "Choirbook", "date_start": 1375, "date_end": 1399, "artist_display": "Italian"},
            {"id": 2, "title": "Undated", "date_start": None},
            {"id": 3, "title": "Modern", "date_start": 2000, "date_end": 2000},
            {"id": 4, "title": "A book", "date_start": 1600, "date_end": 1600,
             "artist_title": "Jane Example", "artist_display": "Jane Example\nEngland"},
            {"id": "../bad", "title": "Invalid", "date_start": 1400},
        ]}
        with patch.object(engine, "get_json", return_value=records):
            data = engine.search(self.payload(mode="topic", query="choirbook", sources=["artic"], to_year=1899))
        self.assertEqual(len(data["results"]), 2)
        by_id = {record["id"]: record for record in data["results"]}
        result = by_id["artic:1"]
        self.assertEqual((result["kind"], result["year"]), ("catalog", 1375))
        self.assertEqual(result["excerpt"], "Date range: 1375–1399\nArtist display: Italian")
        self.assertEqual(result["creators"], "")
        self.assertEqual(result["url"], "https://www.artic.edu/artworks/1")
        self.assertEqual(by_id["artic:4"]["creators"], "Jane Example")

    def test_exact_matches_line_wrapped_ocr_but_not_noncontiguous_terms(self):
        sample, match = engine.excerpt("There was a fire in Lon-\ndon last week.", "A fire in London")
        self.assertTrue(match)
        self.assertIn("a fire in London", sample)
        self.assertEqual(engine.excerpt("A fire broke out in London.", "a fire in London"), ("", False))

    def test_related_excerpt_finds_visible_match_after_long_ocr_words(self):
        text = ("sun " + ("longword" * 12 + " ") * 6 + "healing " + "filler " * 45
                + "sun healing in a short readable passage.")
        snippet, exact = engine.excerpt(text, "solar healing", ["sun", "healing"])
        self.assertFalse(exact)
        self.assertIn("sun healing in a short readable passage", snippet)
        self.assertLessEqual(len(snippet), 480)

    def test_related_excerpt_prefers_window_with_more_distinct_terms(self):
        text = "sun worship " + "filler " * 45 + "sun worship healing"
        snippet, exact = engine.excerpt(text, "solar customs", ["sun", "worship", "healing"])
        self.assertFalse(exact)
        self.assertIn("sun worship healing", snippet)

    def test_exact_match_handles_combining_marks_without_splitting_words(self):
        text = "Le cafe\u0301 parisien"
        self.assertEqual(engine.excerpt(text, "le café parisien"), (text, True))
        self.assertEqual(engine.excerpt(text, "le cafe parisien"), ("", False))
        arabic = "هذا كِتاب جديد"
        self.assertEqual(engine.excerpt(arabic, arabic), (arabic, True))
        self.assertEqual(engine.excerpt(arabic, "تاب جديد"), ("", False))

    def test_exact_cannot_search_catalogs_and_rejects_reversed_years(self):
        for change in ({"sources": ["cleveland"]}, {"from_year": 1900, "to_year": 1700},
                       {"from_year": True}, {"query": "London"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                engine.validate(self.payload(**change))

    def test_openlibrary_filters_years_before_the_provider_result_limit(self):
        records = {"numFound": 62, "docs": [
            {"key": "/works/OL1W", "title": "A diary", "first_publish_year": 1820},
            {"key": "/works/OL2W", "title": "Undated"},
            {"key": "/works/OL3W", "title": "Modern", "first_publish_year": 2020},
        ]}
        with patch.object(engine, "get_json", return_value=records) as fetch:
            response = engine.search(self.payload(mode="topic", query="religious diary", sources=["openlibrary"],
                                                  from_year=1700, to_year=1899))
        self.assertEqual(fetch.call_args.args[1]["q"], "religious diary first_publish_year:[1700 TO 1899]")
        self.assertEqual([r["title"] for r in response["results"]], ["A diary"])
        self.assertIn("first 3 of 62", response["sources"][0]["note"])

    def test_openlibrary_unbounded_search_keeps_undated_records(self):
        records = {"numFound": 1, "docs": [{"key": "/works/OL1W", "title": "Undated"}]}
        with patch.object(engine, "get_json", return_value=records) as fetch:
            response = engine.search(self.payload(mode="topic", query="diary", sources=["openlibrary"]))
        self.assertEqual(fetch.call_args.args[1]["q"], "diary")
        self.assertEqual([r["title"] for r in response["results"]], ["Undated"])

    def test_exact_result_preserves_the_complete_phrase_at_the_excerpt_limit(self):
        match = "fire" + "." * 640 + "London"
        candidates = ([{"identifier": "visible"}], 1)
        with patch.object(engine, "archive_candidates", return_value=candidates):
            with patch.object(engine, "public_ocr", return_value=("context " * 20 + match, "")):
                data = engine.search(self.payload(query="fire London", sources=["archive"]))
        self.assertEqual(data["results"][0]["kind"], "exact")
        self.assertEqual(data["results"][0]["excerpt"], match)

    def test_an_oversized_ocr_match_does_not_hide_a_later_readable_match(self):
        oversized = "fire" + "." * 700 + "London"
        self.assertEqual(engine.excerpt(oversized, "fire London"), ("", False))
        snippet, exact = engine.excerpt(oversized + ". Then fire, London.", "fire London")
        self.assertTrue(exact)
        self.assertIn("fire, London", snippet)

    def test_wikisource_uses_excerpt_not_title_and_filters_known_year(self):
        records = {"query": {"search": [
            {"title": "Chronicle (1667)", "pageid": 1, "snippet": "Here was <span>a fire</span> in London."},
            {"title": "A fire in London (1666)", "pageid": 2, "snippet": "Catalog title only."},
            {"title": "Chronicle (2000)", "pageid": 3, "snippet": "Here was a fire in London."},
        ]}}
        with patch.object(engine, "get_json", return_value=records):
            data = engine.search(self.payload(from_year=1600, to_year=1700))
        self.assertEqual([(r["id"], r["kind"]) for r in data["results"]], [("wikisource:en:1", "exact")])
        self.assertIn("a fire in London", data["results"][0]["excerpt"])
        self.assertEqual(data["results"][0]["matched_phrase"], "a fire in London")

    def test_archive_never_fetches_private_or_overlimit_ocr(self):
        metadata = {"metadata": {}, "files": [
            None,
            {"name": None, "format": "DjVuTXT", "size": "100"},
            {"name": "private_djvu.txt", "format": "DjVuTXT", "size": "350", "private": "true"},
            {"name": "large_djvu.txt", "format": "DjVuTXT", "size": str(engine.MAX_OCR + 1)},
            {"name": "public_djvu.txt", "format": "DjVuTXT", "size": "100"},
        ]}
        with patch.object(engine, "get_json", return_value=metadata), patch.object(engine, "read", return_value=b"Text") as read:
            body, url = engine.public_ocr("book")
        self.assertEqual(body, "Text")
        self.assertEqual(url, "https://archive.org/download/book/public_djvu.txt")
        read.assert_called_once_with(url, engine.MAX_OCR, timeout=8)

    def test_archive_skips_ambiguous_or_lendable_ocr_metadata(self):
        files = [{"name": "public_djvu.txt", "format": "DjVuTXT", "size": "100"}]
        for info in (None, {"lending___is_lendable": True}, {"access-restricted-item": "yes"}):
            with self.subTest(info=info), patch.object(engine, "get_json", return_value={
                "metadata": info, "files": files,
            }), patch.object(engine, "read") as read:
                self.assertEqual(engine.public_ocr("book"), ("", ""))
                read.assert_not_called()

    def test_archive_withholds_unverified_results_from_exact_search(self):
        items = [{"identifier": "archive-a", "title": "Record"},
                 {"identifier": "archive-b", "title": "A fire in London"}]
        def ocr(id_):
            return ("There was a fire in London.", "https://archive.org/example.txt") if id_ == "archive-a" else ("", "")

        with patch.object(engine, "archive_candidates", return_value=(items, 2)), patch.object(engine, "public_ocr", side_effect=ocr):
            data = engine.search(self.payload(sources=["archive"]))
        self.assertEqual([r["id"] for r in data["results"]], ["archive:archive-a"])
        self.assertIn("1 could not be scanned", data["sources"][0]["note"])

    def test_related_keeps_catalog_leads_and_reports_provider_error(self):
        record = engine.row("cleveland", 123, "London manuscript", "https://example.org/record")
        providers = {"cleveland": lambda *a: ([record], ""), "wikisource": lambda *a, **kw: (_ for _ in ()).throw(TimeoutError())}
        with patch.dict(engine.PROVIDERS, providers):
            data = engine.search(self.payload(mode="related", sources=["cleveland", "wikisource"]))
        self.assertEqual(data["results"][0]["kind"], "catalog")
        self.assertEqual([r["status"] for r in data["sources"]], ["ok", "unavailable"])

    def test_progress_counts_completed_collections_including_failures(self):
        record = engine.row("cleveland", 123, "Diary", "https://example.org/record")
        providers = {"cleveland": lambda *args: ([record], ""),
                     "wellcome": lambda *args: (_ for _ in ()).throw(TimeoutError())}
        progress = []
        with patch.dict(engine.PROVIDERS, providers):
            data = engine.search(self.payload(query="diary", mode="topic", sources=["cleveland", "wellcome"]),
                                 on_progress=lambda done, total: progress.append((done, total)))
        self.assertEqual(progress, [(1, 2), (2, 2)])
        self.assertEqual([r["status"] for r in data["sources"]], ["ok", "unavailable"])

    def test_translate_then_verify_in_target_collection(self):
        def response(url, params):
            if "mymemory" in url:
                self.assertEqual(params["langpair"], "en|fr")
                return {"responseStatus": 200, "responseData": {"translatedText": "Un incendie à Londres"}}
            self.assertTrue(url.startswith("https://fr.wikisource.org/"))
            return {"query": {"search": [{"title": "Gazette", "pageid": 8, "snippet": "Un incendie à Londres."}]}}

        with patch.object(engine, "get_json", side_effect=response):
            data = engine.search(self.payload(language="fr", translate=True))
        self.assertEqual(data["translated_query"], "Un incendie à Londres")
        self.assertEqual(data["results"][0]["kind"], "translated")
        self.assertEqual(data["results"][0]["matched_phrase"], "Un incendie à Londres")
        self.assertEqual(data["results"][0]["url"], "https://fr.wikisource.org/?curid=8")

    def test_delpher_checks_article_ocr_and_excludes_post_cutoff(self):
        index = ET.fromstring("""<response>
          <numberOfRecords>2</numberOfRecords><records>
            <recordData><title>Gazette</title><publisher>Amsterdam printer</publisher><date>1749/01/01</date>
              <identifier>https://resolver.kb.nl/resolve?urn=ddd:100:mpeg21:a0:ocr</identifier>
            </recordData><recordData><title>Newer paper</title><date>1901/01/01</date>
              <identifier>https://resolver.kb.nl/resolve?urn=ddd:200:mpeg21:a0:ocr</identifier>
            </recordData>
          </records></response>""")
        with patch.object(engine, "xml_read", side_effect=[index, ET.fromstring("<text><p>Een groote brand.</p></text>")]) as fetch:
            data = engine.search(self.payload(query="groote brand", language="nl", sources=["delpher"], to_year=1899))
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([(r["year"], r["kind"]) for r in data["results"]], [(1749, "exact")])
        self.assertEqual(data["results"][0]["publisher"], "Amsterdam printer")
        self.assertEqual(data["results"][0]["author"], "")

    def test_sort_uses_actual_download_counts_and_keeps_unknown_last(self):
        base = "https://archive.org/details/"
        records = [engine.row("archive", key, key, base + key, downloads=count)
                   for key, count in (("unknown", None), ("b", 9), ("a", 0))]
        with patch.dict(engine.PROVIDERS, archive=lambda *args, **kwargs: (records, "", None)):
            data = engine.search(self.payload(mode="topic", sources=["archive"], order="rare", journals_only=True))
        self.assertEqual([r["downloads"] for r in data["results"]], [0, 9, None])

    def test_malformed_collection_response_does_not_discard_other_results(self):
        record = engine.row("cleveland", 1, "Historical diary", "https://example.org/diary")
        malformed = {"results": [{"id": "jqt847gp", "production": [None]}], "totalResults": 1}
        with patch.object(engine, "get_json", return_value=malformed):
            with patch.dict(engine.PROVIDERS, cleveland=lambda *args: ([record], "")):
                data = engine.search(self.payload(query="diary", mode="topic", sources=["wellcome", "cleveland"]))
        self.assertEqual([source["status"] for source in data["sources"]], ["unavailable", "ok"])
        self.assertEqual([r["title"] for r in data["results"]], ["Historical diary"])

    def test_partial_archive_batch_does_not_publish_rows_or_continuation(self):
        archive = engine.row("archive", "a", "Partial batch", "https://archive.org/details/a")
        wellcome = engine.row("wellcome", "w", "Historical diary", "https://example.org/diary")
        with patch.dict(engine.PROVIDERS, archive=lambda *a, **kw: ([archive, None], "", 2),
                        wellcome=lambda *a: ([wellcome], "")):
            data = engine.search(self.payload(query="diary", mode="topic", sources=["archive", "wellcome"]))
        self.assertEqual([(s["status"], s["count"]) for s in data["sources"]], [("unavailable", 0), ("ok", 1)])
        self.assertEqual([r["id"] for r in data["results"]], [wellcome["id"]])
        self.assertIsNone(data["continuation"])

    def test_collection_registry_matches_available_adapters(self):
        self.assertEqual(set(engine.SOURCES), set(engine.PROVIDERS))
        self.assertLessEqual(set(engine.KEY_INFO), set(engine.PROVIDERS))

    def test_provider_options_are_routed_without_leaking_the_api_key(self):
        archive = Mock(return_value=([], "", None))
        delpher = Mock(return_value=([], ""))
        wikisource = Mock(return_value=([], ""))
        europeana = Mock(return_value=([], ""))
        with patch.dict(engine.PROVIDERS, archive=archive, delpher=delpher, wikisource=wikisource, europeana=europeana):
            data = engine.search(self.payload(mode="topic", sources=["archive", "delpher", "wikisource", "europeana"],
                                              order="oldest", language="fr", journals_only=True),
                                 api_keys={"europeana": " example-key "})
        self.assertEqual(archive.call_args.kwargs, {"order": "oldest", "journals_only": True})
        self.assertEqual(delpher.call_args.kwargs, {"order": "oldest"})
        self.assertEqual(wikisource.call_args.kwargs, {"language": "fr"})
        self.assertEqual(europeana.call_args.kwargs, {"api_key": "example-key"})
        self.assertTrue(all(source["status"] == "ok" for source in data["sources"]))

    def test_provider_read_retries_one_transient_timeout(self):
        with patch.object(engine, "urlopen", side_effect=[TimeoutError(), io.BytesIO(b"ok")]) as open_url:
            with patch.object(engine.time, "sleep"):
                self.assertEqual(engine.read("https://example.org", 10), b"ok")
        self.assertEqual(open_url.call_count, 2)

    def test_interrupted_response_preserves_other_collections(self):
        record = engine.row("wellcome", "diary", "Diary", "https://example.org")
        with patch.dict(engine.PROVIDERS, wellcome=lambda *args: ([record], "")):
            with patch.object(engine, "urlopen", side_effect=IncompleteRead(b"partial")) as request:
                with patch.object(engine.time, "sleep"):
                    data = engine.search(self.payload(query="diary", mode="topic",
                                                      sources=["archive", "wellcome"]))
        self.assertEqual(request.call_count, 2)
        self.assertEqual([source["status"] for source in data["sources"]], ["unavailable", "ok"])
        self.assertEqual(data["results"], [record])

    def test_archive_pagination_preserves_original_query_and_details(self):
        one = engine.row("archive", "a", "First result", "https://archive.org/details/a", "exact",
                         snippet="Un incendie à Londres")
        two = engine.row("archive", "b", "Next result", "https://archive.org/details/b", "exact",
                         snippet="Un incendie à Londres")

        def fake_archive(*args, **kwargs):
            if kwargs.get("page", 1) == 1:
                return [one], "Candidates 1–5 of 6.", 2
            self.assertEqual(kwargs["page"], 2)
            self.assertEqual(kwargs["query"], "Un incendie à Londres")
            self.assertEqual(kwargs["hi"], 1899)
            return [two], "Candidates 6–6 of 6.", None

        with patch.dict(engine.PROVIDERS, archive=fake_archive), patch.object(engine, "archive", new=fake_archive):
            with patch.object(engine, "translated_text", side_effect=["Un incendie à Londres", ""]) as translate:
                data = engine.search(self.payload(language="fr", translate=True, sources=["archive"], to_year=1899))
                next_data = engine.continue_archive(data["continuation"])

        self.assertEqual(translate.call_count, 2)
        self.assertEqual(next_data["results"][0]["kind"], "translated")
        self.assertEqual(next_data["results"][0]["matched_phrase"], "Un incendie à Londres")
        self.assertIsNone(next_data["continuation"])

    def test_random_archive_batches_are_unique_and_preserve_the_search(self):
        continuation = dict(query="Un incendie à Londres", mode="exact", terms=["incendie"], hint="gazette",
                            lo=1600, hi=1899, order="oldest", journals_only=True, page=2,
                            translated=True, visited=[1])
        original = dict(continuation, visited=[1])
        calls = []

        def fake_archive(**kwargs):
            calls.append(kwargs)
            page = kwargs["page"]
            record = engine.row("archive", str(page), "Gazette", f"https://archive.org/details/{page}",
                                "exact", snippet="Un incendie à Londres")
            return [record], f"Batch {page}", page + 1 if page < 4 else None

        with patch.object(engine, "archive_candidates", return_value=([], 18)) as candidates:
            with patch.object(engine, "archive", side_effect=fake_archive):
                with patch.object(engine.random, "choice", side_effect=lambda choices: choices[-1]) as choose:
                    random_batch = engine.continue_archive(continuation, explore=True)
                    self.assertEqual(choose.call_args.args[0], [2, 3, 4])
                    self.assertEqual(random_batch["continuation"]["visited"], [1, 4])
                    self.assertEqual(random_batch["continuation"]["page"], 2)
                    self.assertEqual(random_batch["results"][0]["kind"], "translated")
                    self.assertEqual(random_batch["results"][0]["matched_phrase"], continuation["query"])
                    sequential = engine.continue_archive(random_batch["continuation"])
                    final = engine.continue_archive(sequential["continuation"], explore=True)
        self.assertEqual(continuation, original)
        self.assertEqual([call["page"] for call in calls], [4, 2, 3])
        self.assertTrue(all(call["hi"] == 1899 and call["lo"] == 1600 and call["journals_only"]
                            and call["query"] == continuation["query"] for call in calls))
        self.assertIsNone(final["continuation"])
        self.assertEqual(candidates.call_count, 2)

        legacy = dict(continuation, page=3)
        del legacy["visited"]
        with patch.object(engine, "archive_candidates", return_value=([], 18)):
            with patch.object(engine, "archive", side_effect=fake_archive):
                with patch.object(engine.random, "choice", side_effect=lambda choices: choices[-1]) as choose:
                    engine.continue_archive(legacy, explore=True)
        self.assertEqual(choose.call_args.args[0], [3, 4])

    def test_random_archive_exhaustion_clears_continuation(self):
        continuation = dict(query="fire London", mode="exact", terms=["fire", "london"],
                            hint="", lo=None, hi=1899, order="evidence", journals_only=False,
                            page=3, translated=False, visited=[1, 2])
        with patch.object(engine, "archive_candidates", return_value=([], 10)):
            with patch.object(engine, "archive") as scan:
                result = engine.continue_archive(continuation, explore=True)
        scan.assert_not_called()
        self.assertIsNone(result["continuation"])
        self.assertEqual(result["results"], [])
        self.assertIn("No unchecked", result["sources"][0]["note"])

    def test_random_archive_scan_still_requires_verified_exact_text(self):
        def candidates(*args):
            page = args[-1]
            return [{"identifier": f"page{page}good", "title": "Good"},
                    {"identifier": f"page{page}bad", "title": "Unverified"}], 12

        def ocr(identifier):
            return ("a fire in London", "https://archive.org/example.txt") if identifier.endswith("good") else ("", "")

        with patch.object(engine, "archive_candidates", side_effect=candidates), patch.object(engine, "public_ocr", side_effect=ocr):
            first = engine.search(self.payload(sources=["archive"]))
            with patch.object(engine.random, "choice", side_effect=lambda choices: choices[-1]):
                explored = engine.continue_archive(first["continuation"], explore=True)
        self.assertEqual([r["id"] for r in explored["results"]], ["archive:page3good"])
        self.assertEqual(explored["results"][0]["kind"], "exact")
        self.assertIn("11–12 of 12", explored["sources"][0]["note"])
        self.assertEqual(explored["continuation"]["page"], 2)

    def test_wellcome_returns_dated_diary_as_catalog_record(self):
        data = {"totalResults": 2, "results": [
            {"id": "jqt847gp", "title": "A spiritual diary", "production": [{"dates": [{"label": "1781"}]}],
             "contributors": [{"agent": {"label": "John Rutty"}}]},
            {"id": "unknown1", "title": "Undated diary", "production": [], "contributors": []},
        ]}
        with patch.object(engine, "get_json", return_value=data) as request:
            found = engine.search(self.payload(query="religious diary", mode="topic", sources=["wellcome"],
                                               from_year=1700, to_year=1899))
        params = request.call_args.args[1]
        self.assertEqual(params["production.dates.from"], "1700-01-01")
        self.assertEqual(params["production.dates.to"], "1899-12-31")
        self.assertEqual([(r["title"], r["year"], r["kind"]) for r in found["results"]],
                         [("A spiritual diary", 1781, "catalog")])
        self.assertEqual(found["results"][0]["url"], "https://wellcomecollection.org/works/jqt847gp")
        self.assertEqual(found["results"][0]["author"], "")
        self.assertEqual(found["results"][0]["contributors"], "John Rutty")
        self.assertIn("first 2 of 2", found["sources"][0]["note"])

    def test_library_of_congress_manuscript_leads_respect_years_and_safe_links(self):
        data = {"pagination": {"total": 3}, "results": [
            {"id": "http://www.loc.gov/item/mamcol.021/", "title": "Religious diary",
             "dates": ["1882"], "contributor": ["Horatio Spafford"], "description": ["A <b>diary</b>."]},
            {"id": "https://www.loc.gov/item/ambiguous/", "title": "Long range", "dates": ["1800", "1901"]},
            {"id": "https://example.org/item/unsafe/", "title": "Other site", "dates": ["1882"]},
        ]}
        with patch.object(engine, "get_json", return_value=data) as request:
            result = engine.search(self.payload(query="religious diary", mode="topic",
                                                sources=["locmanuscripts"], to_year=1899))
        self.assertEqual(request.call_args.args[0], "https://www.loc.gov/manuscripts/")
        self.assertEqual(request.call_args.kwargs["timeout"], 12)
        self.assertEqual(len(result["results"]), 1)
        record = result["results"][0]
        self.assertEqual((record["kind"], record["year"]), ("catalog", 1882))
        self.assertEqual(record["url"], "https://www.loc.gov/item/mamcol.021/")
        self.assertEqual(record["contributors"], "Horatio Spafford")
        self.assertEqual(record["excerpt"], "A diary.")

    def test_europe_pmc_historical_article_is_a_catalog_lead(self):
        data = {"hitCount": 2, "resultList": {"result": [
            {"id": "33701129", "source": "MED", "title": "Influence of Sunlight upon the Human Body",
             "firstPublicationDate": "1899-06-01", "authorString": "A Researcher"},
            {"id": "123", "source": "MED", "title": "Later work", "pubYear": "1901"},
        ]}}
        with patch.object(engine, "get_json", return_value=data) as request:
            result = engine.search(self.payload(query="sunlight", mode="topic", sources=["europepmc"],
                                                from_year=1800, to_year=1899))
        self.assertIn("FIRST_PDATE:[1800-01-01 TO 1899-12-31]", request.call_args.args[1]["query"])
        self.assertEqual(len(result["results"]), 1)
        record = result["results"][0]
        self.assertEqual((record["kind"], record["year"], record["author"]), ("catalog", 1899, "A Researcher"))
        self.assertEqual(record["url"], "https://europepmc.org/article/MED/33701129")
        with self.assertRaises(ValueError):
            engine.validate(self.payload(sources=["europepmc"]))

    def test_key_checks_use_only_the_intended_provider(self):
        for source, response, domain, field in (
            ("smithsonian", {"status": 200, "response": {}}, "https://api.si.edu/", "api_key"),
            ("europeana", {"success": True}, "https://api.europeana.eu/", "wskey"),
        ):
            with self.subTest(source=source), patch.object(engine, "get_json", return_value=response) as request:
                self.assertIsNone(engine.check_api_key(source, "private-test-key"))
                self.assertTrue(request.call_args.args[0].startswith(domain))
                self.assertEqual(request.call_args.args[1][field], "private-test-key")
        with patch.object(engine, "get_json", return_value={"success": False}):
            with self.assertRaises(ValueError):
                engine.check_api_key("europeana", "private-test-key")

    def test_wellcome_keeps_ambiguous_dates_only_without_year_bounds(self):
        period = [{"dates": [{"label": "1750-1760"}]}]
        record = {"id": "abc12345", "title": "Diary", "production": period}
        data = {"totalResults": 1, "results": [record]}
        with patch.object(engine, "get_json", return_value=data):
            all_years = engine.search(self.payload(query="diary", mode="topic", sources=["wellcome"]))
            bounded = engine.search(self.payload(query="diary", mode="topic", sources=["wellcome"], to_year=1899))
        self.assertIsNone(all_years["results"][0]["year"])
        self.assertEqual(bounded["results"], [])

    def test_wellcome_is_catalog_only_and_unavailable_is_reported(self):
        with self.assertRaises(ValueError):
            engine.validate(self.payload(sources=["wellcome"]))
        with patch.object(engine, "get_json", side_effect=TimeoutError):
            result = engine.search(self.payload(query="diary", mode="topic", sources=["wellcome"]))
        self.assertEqual(result["sources"][0]["status"], "unavailable")

    def test_national_archives_finds_dated_catalog_record(self):
        data = {"count": 1, "records": [{"id": "N13894571", "title": "Gray, Methodist, religious diary",
                "coveringDates": "1793-1819", "startDate": "01/01/1793", "heldBy": ["Cambridge University Library"]}]}
        with patch.object(engine, "get_json", return_value=data):
            result = engine.search(self.payload(query="religious diary", mode="topic", sources=["nationalarchives"], to_year=1899))
        self.assertEqual(result["results"][0]["year"], 1793)
        self.assertEqual(result["results"][0]["kind"], "catalog")
        self.assertEqual(result["results"][0]["url"], "https://discovery.nationalarchives.gov.uk/details/r/N13894571")
        self.assertIn("1793-1819", result["results"][0]["excerpt"])
        self.assertEqual(result["results"][0]["author"], "")
        self.assertEqual(result["results"][0]["held_by"], "Cambridge University Library")

    def test_smithsonian_uses_record_id_and_never_includes_key_in_result(self):
        data = {"response": {"rowCount": 2, "rows": [
            {"title": "A diary", "id": "internal-id", "content": {
                "freetext": {"date": [{"content": "1871 07 07"}], "name": [{"content": "Henry"}]},
                "descriptiveNonRepeating": {"record_ID": "nmah_529525"}}},
            {"title": "Undated", "content": {"descriptiveNonRepeating": {"record_ID": "other"}}},
        ]}}
        with patch.object(engine, "get_json", return_value=data) as request:
            result = engine.search(self.payload(query="diary", mode="topic", sources=["smithsonian"], to_year=1899),
                                   api_keys={"smithsonian": "secret-value"})
        self.assertEqual(request.call_args.args[1]["api_key"], "secret-value")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["url"], "https://www.si.edu/object/nmah_529525")
        self.assertEqual(result["results"][0]["author"], "")
        self.assertEqual(result["results"][0]["associated_names"], "Henry")
        self.assertNotIn("secret-value", str(result))

    def test_europeana_filters_years_and_removes_api_key_from_links(self):
        data = {"success": True, "totalResults": 1, "items": [{"id": "/317/abc", "title": ["Journal"],
                "dcCreator": ["A writer"], "year": ["1781"], "guid": "https://example.org/?key=secret-value"}]}
        with patch.object(engine, "get_json", return_value=data) as request:
            result = engine.search(self.payload(query="diary", mode="topic", sources=["europeana"], to_year=1899),
                                   api_keys={"europeana": "secret-value"})
        self.assertEqual(request.call_args.args[1]["qf"], "YEAR:[* TO 1899]")
        self.assertEqual(result["results"][0]["url"], "https://www.europeana.eu/item/317/abc")
        self.assertEqual(result["results"][0]["author"], "")
        self.assertEqual(result["results"][0]["creators"], "A writer")
        self.assertNotIn("secret-value", str(result))

    def test_archive_and_cleveland_preserve_creator_role(self):
        archive_items = [{"identifier": "diary", "title": "Diary", "creator": ["A creator"]}]
        with patch.object(engine, "archive_candidates", return_value=(archive_items, 1)):
            archive = engine.search(self.payload(query="diary", mode="topic", sources=["archive"]))
        artwork = {"data": [{"id": 42, "title": "Diary", "creators": [{"description": "A maker"}]}]}
        with patch.object(engine, "get_json", return_value=artwork):
            cleveland = engine.search(self.payload(query="diary", mode="topic", sources=["cleveland"]))
        for result, credit in ((archive, "A creator"), (cleveland, "A maker")):
            self.assertEqual(result["results"][0]["creators"], credit)
            self.assertEqual(result["results"][0]["author"], "")

    def test_missing_and_rejected_keys_are_reported_without_exposing_secrets(self):
        payload = self.payload(query="diary", mode="topic", sources=["smithsonian"])
        with self.assertRaisesRegex(ValueError, "Add an API key"):
            engine.search(payload)
        with patch.object(engine, "get_json", side_effect=HTTPError("https://example.org/?key=secret-value", 403, "no", {}, None)):
            result = engine.search(payload, api_keys={"smithsonian": "secret-value"})
        self.assertEqual(result["sources"][0]["status"], "unavailable")
        self.assertIn("API key", result["sources"][0]["note"])
        self.assertNotIn("secret-value", str(result))

    def test_year_cutoff_does_not_label_undated_records_as_old(self):
        self.assertFalse(engine.in_years(None, None, 1899))
        self.assertTrue(engine.in_years(None, None, None))


if __name__ == "__main__":
    unittest.main()
