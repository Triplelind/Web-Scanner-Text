"""Read and safely update the local list of saved research records."""

import errno
import json
import os
import stat
import tempfile
from contextlib import contextmanager


class SavedListBusy(OSError):
    """Another application window is updating the saved list."""


class InvalidSavedList(ValueError):
    """The saved file is not a readable list of records."""


def with_verified_evidence(record, evidence):
    """Keep earlier verified excerpts when the displayed evidence is updated."""
    passages = record.get("verified_passages", [])
    if not isinstance(passages, list):
        raise InvalidSavedList("The saved record has an invalid verified passages field.")
    passages = list(passages)
    fields = ("kind", "excerpt", "matched_phrase", "evidence_url")
    for item in (record, evidence):
        if (item.get("kind") in {"exact", "translated"} and
                all(isinstance(item.get(field), str) and item[field] for field in fields)):
            passage = {field: item[field] for field in fields}
            if passage not in passages:
                passages.append(passage)
    return dict(record, **evidence, verified_passages=passages)


@contextmanager
def saved_list_lock(path):
    """Hold a nonblocking process lock for a local read/modify/write operation."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    locked = False
    try:
        if os.name == "nt":
            import msvcrt
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise SavedListBusy("Saved records are being updated in another window. Try again.") from exc
                raise
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EAGAIN):
                    raise SavedListBusy("Saved records are being updated in another window. Try again.") from exc
                raise
        locked = True
        yield
    finally:
        try:
            if locked:
                if os.name == "nt":
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def read_saved(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (ValueError, UnicodeError) as exc:
        raise InvalidSavedList("The saved records file is not valid JSON.") from exc
    if not isinstance(data, list):
        raise InvalidSavedList("The saved records file must contain a list.")
    return data


def update_saved(path, record, remove=False, evidence=None):
    """Apply the requested action to the latest list; preserve other entries."""
    with saved_list_lock(path):
        stored = read_saved(path)
        matches = [old for old in stored if isinstance(old, dict) and old.get("id") == record["id"]]
        if evidence is not None:
            if remove:
                raise ValueError("Cannot remove and update a record together.")
            updated = [with_verified_evidence(old, evidence) if isinstance(old, dict) and old.get("id") == record["id"] else old
                       for old in stored]
            if not matches:
                updated.append(with_verified_evidence(record, evidence))
            if updated == stored:
                return False
        else:
            if bool(matches) == (not remove):
                return False
            updated = [old for old in stored if not isinstance(old, dict) or old.get("id") != record["id"]]
            if not remove:
                updated.append(record)
        mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                             dir=path.parent, prefix=".research_list_", suffix=".tmp") as out:
                name = out.name
                json.dump(updated, out, ensure_ascii=False, indent=2)
                out.flush()
                os.fsync(out.fileno())
            if mode is not None:
                os.chmod(name, mode)
            os.replace(name, path)
        finally:
            if name is not None:
                try:
                    os.unlink(name)
                except FileNotFoundError:
                    pass
        return True
