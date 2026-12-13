"""Tests for basic store operations, TTL and LRU eviction."""

from __future__ import annotations

import pytest

from kvstore.store import Store
from tests.conftest import FakeClock


def test_set_get_roundtrip(store):
    store.set("a", "1")
    store.set("b", [1, 2, 3])
    assert store.get("a") == "1"
    assert store.get("b") == [1, 2, 3]


def test_get_missing_returns_default(store):
    assert store.get("nope") is None
    assert store.get("nope", "fallback") == "fallback"


def test_get_none_value_distinguished(store):
    store.set("k", None)
    assert store.exists("k")
    assert store.get("k", "default") is None


def test_delete(store):
    store.set("k", "v")
    assert store.delete("k") is True
    assert store.delete("k") is False
    assert store.get("k") is None


def test_exists_and_contains(store):
    store.set("k", "v")
    assert store.exists("k")
    assert "k" in store
    assert "x" not in store


def test_overwrite(store):
    store.set("k", "old")
    store.set("k", "new")
    assert store.get("k") == "new"


def test_keys_sorted(store):
    store.set("c", "1")
    store.set("a", "1")
    store.set("b", "1")
    assert store.keys() == ["a", "b", "c"]
    assert len(store) == 3


def test_clear(store):
    store.set("a", "1")
    store.clear()
    assert store.keys() == []


def test_set_invalid_ttl(store):
    with pytest.raises(ValueError):
        store.set("k", "v", ttl=0)
    with pytest.raises(ValueError):
        store.set("k", "v", ttl=-5)


def test_expire_invalid_ttl(store):
    store.set("k", "v")
    with pytest.raises(ValueError):
        store.expire("k", 0)


def test_expire_missing_key(store):
    assert store.expire("nope", 10) is False


def test_max_entries_must_be_positive():
    with pytest.raises(ValueError):
        Store(max_entries=0)


# ---------------------------------------------------------------------------
# TTL
# ---------------------------------------------------------------------------


def test_ttl_no_expiry(store):
    store.set("k", "v")
    assert store.ttl("k") == -1


def test_ttl_missing_key(store):
    assert store.ttl("nope") == -2


def test_ttl_counts_down(clock):
    store = Store(clock=clock)
    store.set("k", "v", ttl=10)
    assert store.ttl("k") == 10
    clock.advance(3)
    assert store.ttl("k") == 7


def test_key_expires_after_ttl(clock):
    store = Store(clock=clock)
    store.set("k", "v", ttl=10)
    clock.advance(9.5)
    assert store.get("k") == "v"
    clock.advance(0.5)
    assert store.get("k") is None
    assert store.exists("k") is False
    assert store.ttl("k") == -2


def test_expiry_frees_capacity(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1", ttl=5)
    store.set("b", "2")
    clock.advance(6)
    store.set("c", "3")
    assert store.keys() == ["b", "c"]


def test_explicit_expire(clock):
    store = Store(clock=clock)
    store.set("k", "v")
    assert store.expire("k", 10) is True
    assert store.ttl("k") == 10
    clock.advance(11)
    assert store.get("k") is None


def test_ttl_never_negative(clock):
    store = Store(clock=clock)
    store.set("k", "v", ttl=5)
    clock.advance(100)
    assert store.ttl("k") == -2


# ---------------------------------------------------------------------------
# LRU eviction
# ---------------------------------------------------------------------------


def test_lru_evicts_oldest_inserted(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1")
    store.set("b", "2")
    store.set("c", "3")
    assert store.keys() == ["b", "c"]


def test_lru_get_refreshes_recency(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1")
    store.set("b", "2")
    store.get("a")
    store.set("c", "3")
    assert store.keys() == ["a", "c"]


def test_lru_overwrite_refreshes_recency(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1")
    store.set("b", "2")
    store.set("a", "1b")
    store.set("c", "3")
    assert store.keys() == ["a", "c"]
    assert store.get("a") == "1b"


def test_lru_expired_keys_do_not_count(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1", ttl=1)
    store.set("b", "2")
    clock.advance(2)
    store.set("c", "3")
    store.set("d", "4")
    assert store.keys() == ["c", "d"]


def test_unbounded_store_never_evicts(clock):
    store = Store(clock=clock)
    for i in range(500):
        store.set(f"k{i}", i)
    assert len(store) == 500


def test_expired_and_untouched_keys_still_readable_via_keys(clock):
    store = Store(clock=clock)
    store.set("dead", "1", ttl=1)
    store.set("alive", "2")
    clock.advance(2)
    assert store.keys() == ["alive"]


def test_two_independent_clocks():
    c1, c2 = FakeClock(), FakeClock()
    s1, s2 = Store(clock=c1), Store(clock=c2)
    s1.set("k", "v", ttl=10)
    s2.set("k", "v", ttl=10)
    c1.advance(20)
    assert s1.get("k") is None
    assert s2.get("k") == "v"
