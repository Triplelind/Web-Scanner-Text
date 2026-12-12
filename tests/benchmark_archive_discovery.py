"""Replay captured first batches to measure intended candidate recall, without network access."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import search_engine as engine


def evaluate():
    data = json.loads((Path(__file__).parent / "fixtures" / "archive_discovery.json").read_text(encoding="utf-8"))
    results = []
    for case in data["cases"]:
        docs = [{"identifier": identifier, "title": identifier} for identifier in case["candidates"]]
        response = {"response": {"docs": docs, "numFound": case["total"]}}
        with patch.object(engine, "get_json", return_value=response) as get:
            rows, _ = engine.archive_candidates(case["query"], "exact", engine.keywords(case["query"]),
                                                 case["hint"], case["from_year"], case["to_year"])
        params = dict(get.call_args.args[1])
        assert params["rows"] == "5" and params["page"] == "1"
        assert params["q"] == case["expected_expression"], "Candidate query changed; refresh the captured baseline."
        assert [(key, value) for key, value in get.call_args.args[1] if key == "sort[]"] == [("sort[]", "identifier asc")], \
            "Candidate order changed; refresh the captured baseline."
        rank = next((i for i, row in enumerate(rows, 1) if row["identifier"] == case["target"]), None)
        results.append((case["label"], rank))
    return results


if __name__ == "__main__":
    cases = evaluate()
    for label, rank in cases:
        print(f"{label}: {'rank ' + str(rank) if rank else 'not in first batch'}")
    print(f"Candidate recall at five: {sum(rank is not None for _, rank in cases)}/{len(cases)}")
