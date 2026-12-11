<!-- coderabbit-ai-generated:v1 -->

# Book & Archive Event Finder

A Python desktop application for finding books and historical collection records by topic or from a passage. It searches public library, archive and museum collections and groups matching records.

## Requirements

- Python 3.10 or newer, with Tkinter installed.
- An internet connection for searching collections.
- Some sources require a free API key, which can be added under **File > API Keys**. Available sources depend on their providers.

No third-party Python packages are required. On Linux, Tkinter may need to be installed separately (for example, the `python3-tk` system package on Ubuntu).

## Run

Keep the three Python files in the same folder, then run:

```sh
python book_event_finder_v7.py
```

On systems where Python 3 is invoked as `python3`, use `python3 book_event_finder_v7.py`. This opens a desktop window; it is not a web application.

## Use

- Search by topic or paste a passage to generate related searches. Adjust the source selection, year range and thoroughness before searching.
- Import a text file with one topic per line, or a CSV with topics in the first column, using the batch tab. Batch files may contain up to 200 topics.
- Select a result to see its details, open its link, save it to My list, or export displayed results to CSV.
- Use **File > API Keys** to configure sources that require keys.

Settings, keys and the saved list are stored in the `BookEventFinder` folder in your home directory. The search cache lasts for one hour in the running process. Passage analysis and ranking use local text matching; they do not use AI.

## Project files

- `book_event_finder_v7.py`: current interface, passage analysis, grouping and ranking.
- `book_event_finder_v5.py`: batch input and additional collection sources.
- `book_event_finder_v4.py`: shared collection sources, settings and API-key helpers.
