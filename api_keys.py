"""Save collection API keys in the existing local BookEventFinder settings file."""

import json
import os
import tempfile
from pathlib import Path

from collection_config import COLLECTIONS

KEY_INFO = {key: (collection.label, collection.key_url)
            for key, collection in COLLECTIONS.items() if collection.key_url}
DEFAULT_PATH = Path.home() / "BookEventFinder" / "api_keys.json"


def load_keys(path=DEFAULT_PATH):
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}
    except (ValueError, UnicodeError) as exc:
        raise ValueError("The API key file is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("The API key file must contain a JSON object.")
    return data


def save_keys(path, changes):
    """Atomically update keys while preserving settings used by earlier versions."""
    if any(not isinstance(value, str) for value in changes.values()):
        raise ValueError("API keys must be text.")
    existing = load_keys(path)
    existing.update(changes)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".api_keys_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(existing, file, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass
    return existing
