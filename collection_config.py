"""Collection capabilities shared by search, settings, and the desktop UI."""

from dataclasses import dataclass
from typing import Literal

SearchOption = Literal["language", "order", "journals_only"]


@dataclass(frozen=True)
class Collection:
    label: str
    description: str
    supports_exact: bool = False
    selected_by_default: bool = True
    key_url: str = ""
    search_options: tuple[SearchOption, ...] = ()


# Order controls the collection list shown on the desktop. IDs also appear in
# saved records, so keep them stable when changing labels or adapters.
COLLECTIONS = {
    "archive": Collection("Internet Archive", "Public OCR and catalog", supports_exact=True,
                          search_options=("order", "journals_only")),
    "delpher": Collection("Delpher newspapers", "Historical article OCR", supports_exact=True,
                          search_options=("order",)),
    "wikisource": Collection("Wikisource", "Document text", supports_exact=True, selected_by_default=False,
                             search_options=("language",)),
    "openlibrary": Collection("Open Library", "Book catalog"),
    "wellcome": Collection("Wellcome Collection", "Library and archive catalog"),
    "nationalarchives": Collection("UK National Archives", "Archive catalog"),
    "smithsonian": Collection("Smithsonian", "Museum and library catalog", key_url="https://api.data.gov/signup/"),
    "europeana": Collection("Europeana", "European heritage catalog", key_url="https://api.europeana.eu/en"),
    "cleveland": Collection("Cleveland Museum of Art", "Museum catalog"),
    "loc": Collection("Library of Congress Books", "Library catalog", selected_by_default=False),
    "locmanuscripts": Collection("Library of Congress Manuscripts", "Manuscript catalog", selected_by_default=False),
    "europepmc": Collection("Europe PMC", "Biomedical literature catalog"),
    "crossref": Collection("Crossref", "Scholarly works catalog", selected_by_default=False),
    "artic": Collection("Art Institute of Chicago", "Art and manuscript catalog", selected_by_default=False),
}
