<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:4d601c88063b0b9b3b76216e2e0ed6e84f292f062f1fbaa0525ac9b80b89c798 -->

# Book & Archive Finder

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:f57ca853127b81b865b0f994ccd4972e5f1e4d3201375ce5717358ffb072b3e5 -->

A Python desktop research tool for finding historical articles, tracing passages, and discovering related documents and collection records.

## Why this exists

Research often begins with a question that needs evidence from another time or place. [Leonardo da Vinci's notebooks](https://www.vam.ac.uk/articles/leonardo-da-vincis-notebooks) preserve his observations and investigations of subjects including water and anatomy. In the [Queries at the end of *Opticks*](https://www.newtonproject.ox.ac.uk/view/texts/normalized/NATP00051), Isaac Newton invited others to pursue further investigation. This project supports that continuing work: it helps people follow questions across collections, find primary sources, and leave a trail for the next researcher.

Enter a phrase or topic in English, search public library, archive, and museum collections, and open the original records. You can search a selected language using optional translation, compare excerpts and catalog descriptions, save leads, and export them for further study. For example, search for `religious diary` before 1900 to find catalog records; select a record to see its holding institution and follow its link.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:cbda59a80aba90aec488a7d45cf346c82a6aef16860cfed179c3406c61c0945b -->

A catalog lead is not proof that a document contains the searched words. Availability, translation, and OCR limit coverage; a missing result does not prove a text is absent. The tool cannot determine whether a work is unread or answer a historical question by itself.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:43dfa8eb5e21ffa71b9608b1ec756464e5619d269bc8ffedf73a7b9df5ee1bf3 -->

[See research trails](docs/research-examples.md): Leonardo and the blue sky, Newton on bending light, and a 2026 eclipse linked to a historical test of relativity.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:5647ac430757db2a80d68a24fa00f2eba17c1558bff691bf635b64e2521b7b72 -->

## Run

### Windows download

Download `BookArchiveFinder.exe` from the [latest GitHub release](https://github.com/Triplelind/Web-Scanner-Text/releases/latest) and open it. The Windows x64 executable includes Python and Tkinter; internet access is needed to search collections. Windows may display a warning because the executable is not digitally signed. The release also provides a SHA-256 checksum for checking the download.

### Run from source

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:3941a46e45be0a6af8a269573daa87f967745f506b6017f0f8de3cba390a815a -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:c909c02128bebafe8875f9152c6c037d717afb42faf7dd3a8b36a21c8322c1e3 -->

Install Python 3.10 or newer with Tkinter and virtual environment support. On Ubuntu, these are provided by the `python3-tk` and `python3-venv` packages. The commands below install the dependency in a project-local virtual environment.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:d06b84168a680bef07fc356da2b6faf169f8a3c32f70d3f81e3ee8b46ff424d2 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:9d6f4869727a2d0dd0bc975ccdd18d63bf68ab339a0d599398807291ce7499a3 -->

Linux or macOS:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:4a256164b41037105bf0c2284e18f8b6d3301572566c01e77b43ad36c15d9223 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:c8eaa517c985ffef5b626d991058bfc79113792d322e4b4dde398cd834f6d82b -->

Internet access is required for collection searches and translation. This desktop application needs a graphical session.

<!-- /coderabbit-ai-generated:v1 -->

The title uses Sans Forgetica when it is installed; otherwise it uses the system font. To use it, download the [original font from RMIT’s archived site](https://web.archive.org/web/20200611220322/http://sansforgetica.rmit/Common/Zips/Sans%20Forgetica.zip), install the OpenType file on your computer, and restart the app. RMIT licenses the font for noncommercial use with attribution. Search results and controls use the system font for readability.

<!-- /coderabbit-ai-generated:v1 -->

## Search

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:f6b621a4a2a3afef5e52ed5bbc7a027eb9a4e6ad8ee2c1f32e5ecac83c3d5871 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:22317b38509e994d447e417737cecc72c5ca78534d4b4911552b9bde49129597 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:ca52d47ec4d70b646fb4485848ea07e6bf51c0df07113a2a67574a18aa9e9d9f -->

- **Exact passage** confirms consecutive words in source OCR or a search excerpt. It ignores case, punctuation and spacing. Use a short phrase of 2–24 words. Use **Questions & sources** to load an editable question or search for related works. The examples are starting points, not evidence of attribution. Different translations can use different wording, so a search may not find every version.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->
- **Related texts** extracts distinctive terms and looks for overlapping evidence. Check the excerpt to see why a document matched.
- **Collection search** also surfaces catalog records, including museum objects. A catalog record does not verify that the document contains the search text.
- **To year** defaults to **1899**. Leave the start year blank for all earlier dates reported by the collection. With a year bound set, undated records are excluded. Clear both fields to include undated records. A record's date may be its edition or object creation date, separate from the age of its subject.
- **Archive journals only** restricts Internet Archive to its journals collection. **Fewest downloads** puts records with known Internet Archive download counts first and orders them from lowest to highest. Download counts are not reader counts.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:e8240c290ea319281ad73c0d881f2525970907dea9a2ac00d09997c0f051ecc0 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:7967dbb68eaa1ac8c709f69098cd527e965a8eb7b2f8bb523ec36f4d2fcc33aa -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:0c217de0fda447b1187d1c3c3b67c272aae3463ba07086accc6a66b3c1586a27 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:468c9eb757aef4a32f2693f9178a2b381cc9e718e1d615c76735916acabc00fe -->

- Select a result to inspect the excerpt, open the original collection record or public OCR, copy its link, or save it. The details pane highlights the matched phrase in exact results and matching search terms in titles and other excerpts. Older saved records highlight their stored matching terms. Highlights help locate words; check the source for context. Filter loaded records by title, credit, source, year, or excerpt; the filter also works on your saved list. Export the records currently displayed as a CSV. New CSV files are private to your user on Unix; existing files keep their permissions.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:38c4169516d6482f314ce7fcf518f070f79984721328dea418f67a79f6dd76ad -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:aa153b012127fcd24336ebbb1c0df39f7beae8ff7821c6a76ade48f96d8640cb -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:090f221efa0e8a1c67d3850928d36c06d31a3462c67652f311c9b0b0647167c6 -->

Click a result column heading to sort ascending, descending, then return to the search order. Missing years and download counts stay last. Sorting also applies to saved records and CSV exports. Use **Select available** or **Clear available** to change the collections usable in the current mode; unavailable collections retain their previous selections. Press **Ctrl+F** to focus the loaded-record filter, **Esc** to clear it, and **Enter** on a selected result to open its record.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:d65464380d95e70838ccbcd4d2f947103e2a7cdfb222ed7df1a7add3b72cba69 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:bcec0c898946ef2287ef41c1df668b9bb468cf5a9b9b718693e03a26942b1ce8 -->

Select an Internet Archive record, including one in the saved list, and choose **Verify a passage in this Archive record** to check 2–24 words against that scan’s public OCR. The check reports a matching excerpt, no readable matching excerpt, or unavailable OCR; open the OCR to investigate. Matching ignores case, punctuation and spacing. OCR errors or unavailable text can hide words, and a match should be checked against the scan. The phrase is checked locally after the OCR is downloaded. Choose **Save verified record** to store the matching excerpt and OCR link in the saved list, and retain earlier verified passages in the saved record details. **Use this title in a new search** loads the title for an editable collection search, including Internet Archive.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

### API keys

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:655ed7ef291ad12eb2d043a6eb68e0dcc2ea142e0dd2c5d1743c1657f47f0571 -->

Open **API keys** in the search panel. <!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:7ba1854072bd749efa030aace102d496b115cc9dc9c697e9b03aa1ff033917c5 -->

For Smithsonian or Europeana, choose **Get key** to open its key page. Europeana asks you to sign in to a free account.

<!-- /coderabbit-ai-generated:v1 --> Copy the key, use **Paste** beside that provider, then choose **Save keys**. You can also paste directly into the field. **Check** optionally sends the entered key to that provider to see whether it is accepted now; checking does not save it. The collection is selected once its key is saved. Blank fields disable that collection; clearing a field and saving removes its key. Smithsonian and Europeana return catalog leads in collection and related searches.

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:f07bc56caf615e607b6271a4f89a80b0f12270c9fe05b9bae66bd2edf4ea578c -->

Keys are stored unencrypted in `~/BookEventFinder/api_keys.json` on your computer, alongside keys from older versions. The application preserves the older keys when saving. On Unix, the updated key file is created with permissions for the current user only. A provider may reject an invalid key or rate-limit requests; check the collection report after a search. Current application windows save edited fields under a lock and report conflicting edits. Older application versions do not share this lock.

<!-- /coderabbit-ai-generated:v1 -->

### Search in another language

<!-- /coderabbit-ai-generated:v1 -->

Choose a search language, then leave **Translate English via MyMemory** checked to translate your English query. In that mode your text and optional hint are sent to MyMemory; keep each input within 500 UTF-8 bytes. Turn it off to search using text as entered. The selected language also chooses the Wikisource edition. Other providers receive the translated query, but their records do not always report a document language. **Translated wording** verifies the translated words in a source. It does not verify the English original.

### Example research searches

| Research question | Query and settings |
| --- | --- |
| Accounts of solar beliefs in historic journals | **Related texts** → `sun worship`; add the title hint `sun worship` and select **Internet Archive** and **Archive journals only**. |
| Historical claims about sunlight and health | **Related texts** → `direct sunlight general health`; use `importance of direct sunlight` as a title hint and leave the journals filter off to include pamphlets. |
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:0e36e722a0aa5967d7c3722811ee2baddd0b030ec2e06d84ecc87c70b942667a -->

| The Sun and ancient Egyptian monuments | **Related texts** → `sun Egyptian temples`; use the title hint `the dawn of astronomy` for a targeted search. |
| Religious diaries and spiritual journals | **Collection search** → `religious diary` or `spiritual diary`; select **Wellcome Collection**, **Internet Archive**, and **Open Library**. Try names of traditions, places, or diarists to refine your search. |

<!-- /coderabbit-ai-generated:v1 -->

## Collection coverage

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:ef684b5bf9d9f78912f6513f46dcd5f13734151fb0e3b61ed1d70aa76885af17 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:a9a22fc7f481d8c7613dc5a65a282039e285acb13adf253a15e640ed8ddfb7ee -->

- [Internet Archive](https://archive.org/developers/md-read.html): catalog search and OCR verification in batches of up to five scans. **Scan next Archive batch** continues in order; **Explore random batch** chooses an unchecked batch from the first 100 available batches. Both preserve the search language, date bounds, journal filter, and result order. The report identifies the candidate range checked and how many scans yielded readable OCR. Matching records accumulate without duplicate item IDs. Results and catalog ordering can change, and a random result is not necessarily rare or unread. Only accessible OCR files up to 2 MB are read. Narrow the query to explore beyond the first 100 batches.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->
- [Delpher newspapers](https://www.delpher.nl/nl/kranten): indexed article search and verification from public OCR where available. Historic spelling and OCR errors can affect results.
- [Wikisource](https://www.mediawiki.org/wiki/API:Search): indexed pages in the chosen language, verified against returned snippets.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:4091c4d7146d879edeb5597841683db0d8c6a1ad3f65d7cb42184af4b7ba5dce -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:071cc6b93a2bd2d61fbb618427034bb05cc8dc25715308543c7973c7a139c3be -->

- [Open Library](https://openlibrary.org/dev/docs/api/search), [Wellcome Collection](https://developers.wellcomecollection.org/api/catalogue), and the [Cleveland Museum of Art](https://openaccess-api.clevelandart.org/): catalog leads. Wellcome searches the first 50 matching works and displays an unambiguous production year when available. When a year filter is active, records without one unambiguous year are omitted; clear the year fields to include them. Open Library applies year bounds to its first publication year before returning up to ten records; the collection report shows how many matches it found.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:e91094ec9498658b8735732bc0ae62f38ae6a086e87b722dc80d3fddf794ca42 -->

- [UK National Archives Discovery](https://discovery.nationalarchives.gov.uk/): catalog descriptions from UK archives, with links to the holding institution's records.
- [Smithsonian Open Access](https://www.si.edu/openaccess) and [Europeana](https://apis.europeana.eu/): museum, library and archive catalog leads. These two sources require their own free API keys.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:46da254c0a5b4a47b26f53850c20d74dbab9c945292a31ebed2080ead603c329 -->

- [Library of Congress Books](https://www.loc.gov/books/) and [Manuscripts](https://www.loc.gov/manuscripts/): key-free catalog leads, including historical diaries and archival collections. Select these collections in the search panel; they start unchecked because responses can be slower. Each reviews the first 50 matches and excludes undated or ambiguous records when a year filter is active.
<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:3d34f7459b868c7e717f5f393845e994f55b102fc7bb50ae4bb335973c366c75 -->

- [Europe PMC](https://europepmc.org/): key-free biomedical literature catalog, including historical articles. The first 50 matches are reviewed; its record links may lead to full text or to a publisher. Results are catalog leads, not verified text matches.
- [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/): key-free scholarly metadata for journal articles and other works. The first 50 matches are reviewed; DOI links can lead to paywalled or unavailable texts. The year is the record's issued year.
- [Art Institute of Chicago](https://api.artic.edu/docs/): key-free museum catalog with manuscript leaves, books, and art objects. The first 50 returned records are reviewed. Its displayed year is the beginning of the catalog's date range; ranges can extend beyond the selected end year.

Crossref and the Art Institute start unchecked. Select them for **Collection search** or **Related texts**. Both provide catalog leads, not verified full-text matches.

The app uses [defusedxml](https://pypi.org/project/defusedxml/) to reject document type declarations when reading newspaper XML, including declarations in UTF-16 data.

<!-- /coderabbit-ai-generated:v1 -->
- [MyMemory](https://mymemory.translated.net/doc/spec.php): optional translation, subject to provider quotas and availability.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:544d7a94c8813137b75b24574dd8b424e60672ea0754aaf42b77de25bbbed34b -->

Catalog credits are labeled as authors, creators, contributors, associated names, publishers, or holding institutions according to the collection field. These roles alone do not establish authorship. Older saved records are displayed using their collection’s original field. CSV exports retain the original columns and append the additional credit fields.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:7caa7ba3444305ff07d6579abb7f4ebf866083d90a19533bb923bf2281aaa1b3 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:a7c8315bbbb98204624814c631b14564bb974a86c5ea0d6e70fb47591ddc8f8b -->

Coverage depends on what institutions have digitized, the metadata returned, and the accessible OCR. A zero match does not establish that a text is absent. Provider status is shown in the details pane. During a search, results appear as collections finish, and progress counts completed collections, including unavailable ones. **Cancel search** stops waiting and keeps completed results; requests already sent may finish in the background. The app limits overlapping searches while those requests finish. The finish time is local to your computer. If no collection responds, earlier results remain available and the report explains the latest attempt.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:332ac1387cdd7a8d6975e0fa44c87e2ee33f91ccce62fbd59958b164192e0a40 -->

Saved records are kept in `~/BookEventFinder/research_list.json`. Updates use a temporary file and a lock so two current app windows cannot overwrite each other’s changes. If another window is saving, try again. New saved-list files are private to your user on Unix; existing file permissions are preserved. The previous desktop application, its batch import, and its original saved list remain available with `python3 book_event_finder_v7.py`.

<!-- /coderabbit-ai-generated:v1 -->

## Verify locally

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:da5a67ad5eb7e0453c64c8f1f6c8972ae09d427d4aa80729c7241fd71a26e110 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:03c5ddfdc65930d8a06d114ae2f62fdb4c5a97f426a713cd817fe9e2a43963bd -->

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
xvfb-run -a .venv/bin/python tests/run_smoke.py
```

In an existing graphical session, run `.venv/bin/python tests/run_smoke.py` directly. On Windows, use `.\.venv\Scripts\python.exe tests/run_smoke.py`. The runner discovers every `tests/*_smoke.py` script and runs each in a separate process. CI runs these checks on Windows with Python 3.10, 3.12, and 3.14, and on Linux with the system Python. The Windows executable is still built and checked with Python 3.12.

### Add a collection

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:2dfe58cceabe2da583da6e7a601759b9ef35db73dc732bb9736bf2c86a326a58 -->

Register the stable collection ID, display name, and capabilities in [collection_config.py](collection_config.py), then bind the adapter in `PROVIDERS` in [search_engine.py](search_engine.py). Return records created with `row()` and a collection report note; keep catalog records separate from verified excerpts. Add fixture based tests in [tests/test_search.py](tests/test_search.py) for parsing, filters, and failures. Collection IDs are part of saved records and should stay stable when labels change.

Run `.venv/bin/python tests/benchmark_archive_discovery.py` to replay four captured first-batch examples and report candidate recall. This small historical snapshot measures discovery of the intended catalog record, not whether OCR contains a phrase; it is not a general accuracy estimate.

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->

<!-- /coderabbit-ai-generated:v1 -->


<!-- /coderabbit-ai-generated:v1 -->
