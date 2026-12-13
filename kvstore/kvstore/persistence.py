"""JSON snapshot persistence.

Snapshots store absolute expiry timestamps so that a key with TTL ``EX 60``
saved and reloaded later still has its remaining lifetime.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from .store import Store


def save(store: Store, path: str) -> int:
    """Write ``store`` to ``path`` atomically. Returns the number of keys."""
    now = store.now()
    entries = {}
    for key, value, expires_at in store.items():
        if expires_at is not None and expires_at <= now:
            continue
        entries[key] = {
            "value": value,
            "expires_at": expires_at,
        }
    payload = {"version": 1, "saved_at": now, "entries": entries}
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=directory, prefix=".kvstore-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.replace(tmp_path, path)
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
    return len(entries)


def load(path: str, store: Store | None = None, clock=time.time) -> Store:
    """Load a snapshot from ``path`` into ``store`` (or a fresh one)."""
    with open(path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if not isinstance(payload, dict) or "entries" not in payload:
        raise ValueError(f"{path!r} is not a kvstore snapshot")
    if store is None:
        store = Store(clock=clock)
    now = clock()
    for key, record in payload["entries"].items():
        expires_at = record.get("expires_at")
        if expires_at is not None and expires_at <= now:
            continue
        store.set(key, record["value"])
        if expires_at is not None:
            remaining = expires_at - now
            store.expire(key, remaining)
    return store
