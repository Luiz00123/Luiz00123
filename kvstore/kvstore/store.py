"""Core store: TTL, LRU eviction and transaction support.

Design notes
------------
- Entries live in an ``OrderedDict`` implementing LRU order (front = oldest).
- Each entry stores ``(value, expires_at)`` where ``expires_at`` is a wall
  clock epoch timestamp or ``None`` for no expiry.
- Transactions are stacked overlays. A transaction records a snapshot of the
  versions of keys it has seen so that ``COMMIT`` can detect conflicts with
  concurrent writes (optimistic locking).
- Writes inside a transaction are buffered in the overlay and applied to the
  base store only on commit; ``ROLLBACK`` simply discards the overlay.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict

from .errors import ConflictError, TransactionError

_MISSING = object()


class _Entry:
    __slots__ = ("value", "expires_at")

    def __init__(self, value, expires_at=None):
        self.value = value
        self.expires_at = expires_at


class _Write:
    """A buffered write inside a transaction overlay."""

    __slots__ = ("value", "expires_at", "deleted")

    def __init__(self, value=_MISSING, expires_at=None, deleted=False):
        self.value = value
        self.expires_at = expires_at
        self.deleted = deleted


class _Transaction:
    __slots__ = ("overlay", "watched_versions")

    def __init__(self):
        self.overlay: dict[str, _Write] = {}
        self.watched_versions: dict[str, int] = {}


class Store:
    """In-memory key-value store with TTL, LRU cap and transactions."""

    def __init__(self, max_entries: int | None = None, clock=time.time):
        if max_entries is not None and max_entries <= 0:
            raise ValueError("max_entries must be positive or None")
        self._max_entries = max_entries
        self._clock = clock
        self._data: OrderedDict[str, _Entry] = OrderedDict()
        self._versions: dict[str, int] = {}
        self._local = threading.local()

    @property
    def _transactions(self) -> list[_Transaction]:
        txns = getattr(self._local, "txns", None)
        if txns is None:
            txns = []
            self._local.txns = txns
        return txns

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------
    def _now(self) -> float:
        return self._clock()

    def now(self) -> float:
        """Current store time (the injected clock), as an epoch timestamp."""
        return self._now()

    def _entry_live(self, entry: _Entry | None, now: float | None = None) -> bool:
        if entry is None:
            return False
        if entry.expires_at is None:
            return True
        if now is None:
            now = self._now()
        return entry.expires_at > now

    def _live_entry(self, key: str) -> _Entry | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        if not self._entry_live(entry):
            del self._data[key]
            self._versions.pop(key, None)
            return None
        return entry

    def _touch(self, key: str) -> None:
        self._data.move_to_end(key)

    def _evict_if_full(self) -> None:
        while self._max_entries is not None and len(self._data) > self._max_entries:
            evicted_key, _ = self._data.popitem(last=False)
            self._versions.pop(evicted_key, None)

    def _apply_write(self, key: str, write: _Write) -> None:
        if write.deleted:
            self._data.pop(key, None)
            self._versions.pop(key, None)
        else:
            self._data[key] = _Entry(write.value, write.expires_at)
            self._versions[key] = self._versions.get(key, 0) + 1
            self._touch(key)
            self._evict_if_full()

    # ------------------------------------------------------------------
    # basic operations
    # ------------------------------------------------------------------
    def set(self, key: str, value, ttl: float | None = None) -> None:
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be positive")
        expires_at = self._now() + ttl if ttl is not None else None
        write = _Write(value=value, expires_at=expires_at)
        if self._transactions:
            self._transactions[-1].overlay[key] = write
        else:
            self._apply_write(key, write)

    def get(self, key: str, default=None):
        entry = self._resolve_read(key)
        if entry is None or not self._entry_live(entry):
            self._observe(key)
            return default
        if not self._transactions:
            self._touch(key)
        self._observe(key)
        return entry.value

    def delete(self, key: str) -> bool:
        exists = self.exists(key)
        write = _Write(deleted=True)
        if self._transactions:
            self._transactions[-1].overlay[key] = write
        else:
            self._apply_write(key, write)
        return exists

    def exists(self, key: str) -> bool:
        entry = self._resolve_read(key)
        return entry is not None and self._entry_live(entry)

    def ttl(self, key: str) -> int:
        """Remaining TTL in whole seconds: -1 no expiry, -2 missing."""
        entry = self._resolve_read(key)
        if entry is None or not self._entry_live(entry):
            return -2
        if entry.expires_at is None:
            return -1
        return max(0, int(round(entry.expires_at - self._now())))

    def expire(self, key: str, ttl: float) -> bool:
        """Set TTL on an existing key. Returns False if the key is missing."""
        if ttl <= 0:
            raise ValueError("ttl must be positive")
        if not self.exists(key):
            return False
        expires_at = self._now() + ttl
        write = _Write(value=self._resolve_read(key).value, expires_at=expires_at)
        if self._transactions:
            self._transactions[-1].overlay[key] = write
        else:
            self._apply_write(key, write)
        return True

    def keys(self) -> list[str]:
        return sorted(key for key, _, _ in self.items())

    def items(self) -> list[tuple[str, object, float | None]]:
        """Live entries as ``(key, value, expires_at)`` triples."""
        now = self._now()
        overlay = self._collect_overlay() if self._transactions else None
        result = []
        for key, entry in self._data.items():
            if not self._entry_live(entry, now):
                continue
            write = overlay.get(key) if overlay else None
            if write is not None:
                if write.deleted:
                    continue
                result.append((key, write.value, write.expires_at))
            else:
                result.append((key, entry.value, entry.expires_at))
        if overlay:
            for key, write in overlay.items():
                if key not in self._data and not write.deleted:
                    result.append((key, write.value, write.expires_at))
        return result

    def clear(self) -> None:
        if self._transactions:
            raise TransactionError("cannot clear inside a transaction")
        self._data.clear()
        self._versions.clear()

    def __len__(self) -> int:
        return len(self.keys())

    def __contains__(self, key: str) -> bool:
        return self.exists(key)

    # ------------------------------------------------------------------
    # transaction support
    # ------------------------------------------------------------------
    def _collect_overlay(self) -> dict[str, _Write]:
        merged: dict[str, _Write] = {}
        for txn in self._transactions:
            merged.update(txn.overlay)
        return merged

    def _resolve_read(self, key: str) -> _Entry | None:
        entry = self._live_entry(key)
        if not self._transactions:
            return entry
        overlay = self._collect_overlay()
        write = overlay.get(key)
        if write is not None:
            if write.deleted:
                return None
            return _Entry(write.value, write.expires_at)
        return entry

    def _observe(self, key: str) -> None:
        if self._transactions:
            txn = self._transactions[-1]
            if key not in txn.watched_versions:
                txn.watched_versions[key] = self._versions.get(key, 0)

    def begin(self) -> None:
        self._transactions.append(_Transaction())

    def commit(self) -> None:
        if not self._transactions:
            raise TransactionError("no open transaction")
        txn = self._transactions.pop()
        if self._transactions:
            parent = self._transactions[-1]
            parent.overlay.update(txn.overlay)
            for key, version in txn.watched_versions.items():
                parent.watched_versions.setdefault(key, version)
            return
        stale = [
            key
            for key, version in txn.watched_versions.items()
            if self._versions.get(key, 0) != version
        ]
        if stale:
            raise ConflictError(stale)
        now = self._now()
        for key, write in txn.overlay.items():
            if (
                not write.deleted
                and write.expires_at is not None
                and write.expires_at <= now
            ):
                continue
            self._apply_write(key, write)

    def rollback(self) -> None:
        if not self._transactions:
            raise TransactionError("no open transaction")
        self._transactions.pop()

    def transaction(self):
        """Context manager: commit on success, rollback on exception."""
        return _TransactionContext(self)


class _TransactionContext:
    def __init__(self, store: Store):
        self._store = store

    def __enter__(self) -> Store:
        self._store.begin()
        return self._store

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self._store.commit()
        else:
            self._store.rollback()
        return False
