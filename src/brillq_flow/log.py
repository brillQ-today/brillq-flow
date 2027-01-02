"""The log of decisions: a file of JSON lines that several sessions and programs may share.

Every record names its session and has a number that goes on through the file. Whoever writes has the file to itself
meanwhile, adds all of the records or none, and starts on a line of its own when a crash has cut the last one off."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import shutil
import sys
import time
from collections.abc import Iterable, Iterator
from io import FileIO
from itertools import chain
from pathlib import Path
from typing import Any

BLOCK = 1 << 16


@contextlib.contextmanager
def _alone(handle: int) -> Iterator[None]:
    """Keep other writers out, in this program and in others."""
    if sys.platform == "win32":
        import msvcrt

        os.lseek(handle, 1 << 40, os.SEEK_SET)  # a place far behind the text, which everybody can go on reading
        while True:
            try:
                msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)  # LK_LOCK tries once a second, and gives up after ten
                break
            except PermissionError:
                time.sleep(0.01)
        try:
            yield
        finally:
            os.lseek(handle, 1 << 40, os.SEEK_SET)
            msvcrt.locking(handle, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX)  # until the file is closed
        yield


def _record(line: bytes) -> dict[str, Any]:
    """The record in a line, or an empty one. A record is an object that says which event it is."""
    try:
        record = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return record if isinstance(record, dict) and isinstance(record.get("event"), str) else {}


def _lines(entries: Iterable[dict[str, Any]], number: int) -> bytes:
    return b"".join(json.dumps({"number": n, **entry}, ensure_ascii=False).encode("utf-8", "backslashreplace") + b"\n"
                    for n, entry in enumerate(entries, number))


def _backwards(file: FileIO) -> Iterator[bytes]:
    """The lines of a file from the last one to the first. What stands behind the last line feed comes first."""
    end, rest = file.seek(0, os.SEEK_END), b""
    while end:
        start = max(0, end - BLOCK)
        file.seek(start)
        first, *lines = (file.read(end - start) + rest).split(b"\n")
        yield from reversed(lines)
        end, rest = start, first
    yield rest


def _last(lines: Iterable[bytes], key: str) -> int:
    return next((found for line in lines if isinstance(found := _record(line).get(key), int)), 0)


def last_decision(path: Path) -> int:
    """The number of the last decision in a log, or 0."""
    try:
        with path.open("rb", buffering=0) as file:
            return _last((line for line in _backwards(file) if b'"decision"' in line), "id")
    except OSError:  # no log yet, or none that can be read: then writing says so
        return 0


def append(path: Path, entries: list[dict[str, Any]]) -> int:
    """Add entries to a log, all or none. Returns how long the file is then."""
    with path.open("ab+", buffering=0) as file, _alone(file.fileno()):
        end = file.seek(0, os.SEEK_END)
        lines = _backwards(file)
        cut = next(lines)
        data = memoryview((b"\n" if cut else b"") + _lines(entries, _last(chain([cut], lines), "number") + 1))
        try:
            while data:
                data = data[file.write(data):]
            os.fsync(file.fileno())
        except OSError:
            with contextlib.suppress(OSError):
                file.truncate(end)
            raise
        return file.seek(0, os.SEEK_END)


def replace(path: Path, entries: list[dict[str, Any]]) -> int:
    """Put a file with exactly these entries in the place of what was there. Whoever reads sees the one or the other, whole."""
    path = Path(os.path.realpath(path))  # a link stays a link
    fresh = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with fresh.open("xb") as file:
            size = file.write(_lines(entries, 1))
            file.flush()
            os.fsync(file.fileno())
        if path.exists():
            shutil.copymode(path, fresh)
        os.replace(fresh, path)
    except BaseException:
        fresh.unlink(missing_ok=True)
        raise
    return size


def records(path: str | Path) -> Iterator[dict[str, Any]]:
    """`read_log` one record at a time."""
    with open(path, "rb") as file:
        for number, line in enumerate(file, 1):
            if line.strip():
                yield _record(line) or {"event": "unreadable", "line": number}


def read_log(path: str | Path) -> list[dict[str, Any]]:
    """The records of a log in order, whichever way it was written. A line that is no record, such as one that a crash cut
    off, stands as ``{"event": "unreadable", "line": 3}``."""
    return list(records(path))
