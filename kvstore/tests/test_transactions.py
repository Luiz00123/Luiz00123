"""Tests for transactions and optimistic locking."""

from __future__ import annotations

import threading

import pytest

from kvstore.errors import ConflictError, TransactionError
from kvstore.store import Store


def test_commit_applies_writes(store):
    store.begin()
    store.set("a", "1")
    store.set("b", "2")
    assert store.get("a") == "1"
    store.commit()
    assert store.get("a") == "1"
    assert store.get("b") == "2"


def test_rollback_discards_writes(store):
    store.set("a", "old")
    store.begin()
    store.set("a", "new")
    store.delete("a")
    store.rollback()
    assert store.get("a") == "old"


def test_delete_inside_transaction(store):
    store.set("a", "1")
    store.begin()
    assert store.delete("a") is True
    assert store.exists("a") is False
    store.commit()
    assert store.exists("a") is False


def test_delete_nonexistent_inside_transaction_returns_false(store):
    store.begin()
    assert store.delete("ghost") is False
    store.commit()
    assert store.exists("ghost") is False


def test_delete_then_set_same_key_in_transaction(store):
    store.set("a", "1")
    store.begin()
    store.delete("a")
    store.set("a", "2")
    store.commit()
    assert store.get("a") == "2"


def test_transaction_reads_see_base_state(store):
    store.set("a", "base")
    store.begin()
    store.set("a", "overlay")
    assert store.get("other") is None
    assert store.get("a") == "overlay"
    store.rollback()
    assert store.get("a") == "base"


def test_nested_transactions_commit_inner_first(store):
    store.set("a", "0")
    store.begin()
    store.set("a", "outer")
    store.begin()
    store.set("b", "inner")
    store.commit()
    assert store.get("a") == "outer"
    assert store.get("b") == "inner"
    store.commit()
    assert store.get("b") == "inner"


def test_outer_rollback_undoes_committed_inner_writes(store):
    store.begin()
    store.set("a", "outer")
    store.begin()
    store.set("b", "inner")
    store.commit()
    assert store.get("b") == "inner"
    store.rollback()
    assert store.get("a") is None
    assert store.get("b") is None


def test_nested_rollback_keeps_outer_pending_writes(store):
    store.begin()
    store.set("a", "outer")
    store.begin()
    store.set("b", "inner")
    store.rollback()
    assert store.get("a") == "outer"
    assert store.get("b") is None
    store.commit()
    assert store.get("a") == "outer"
    assert store.get("b") is None


def _run_in_thread(fn):
    error = []

    def target():
        try:
            fn()
        except BaseException as exc:
            error.append(exc)

    thread = threading.Thread(target=target)
    thread.start()
    thread.join()
    if error:
        raise error[0]


def test_conflict_detected_on_watched_key(clock):
    store = Store(clock=clock)
    store.set("k", "v0")
    store.begin()
    _ = store.get("k")
    _run_in_thread(lambda: store.set("k", "concurrent"))
    with pytest.raises(ConflictError) as excinfo:
        store.commit()
    assert excinfo.value.keys == ["k"]
    assert store.get("k") == "concurrent"


def test_conflict_when_key_deleted_by_other(clock):
    store = Store(clock=clock)
    store.set("k", "v0")
    store.begin()
    _ = store.get("k")
    _run_in_thread(lambda: store.delete("k"))
    with pytest.raises(ConflictError):
        store.commit()


def test_no_conflict_without_reads(clock):
    store = Store(clock=clock)
    store.set("k", "v0")
    store.begin()
    store.set("k", "mine")
    _run_in_thread(lambda: store.set("k", "concurrent"))
    store.commit()
    assert store.get("k") == "mine"


def test_unread_keys_do_not_conflict(clock):
    store = Store(clock=clock)
    store.set("other", "x")
    store.begin()
    store.set("mine", "y")
    store.set("other", "changed")
    store.commit()
    assert store.get("mine") == "y"
    assert store.get("other") == "changed"


def test_conflict_discards_transaction_writes(clock):
    store = Store(clock=clock)
    store.set("k", "v0")
    store.begin()
    _ = store.get("k")
    store.set("new", "pending")
    _run_in_thread(lambda: store.set("k", "concurrent"))
    with pytest.raises(ConflictError):
        store.commit()
    assert store.get("new") is None


def test_keys_inside_transaction(clock):
    store = Store(clock=clock)
    store.set("a", "1")
    store.begin()
    store.set("b", "2")
    store.delete("a")
    assert store.keys() == ["b"]
    store.rollback()
    assert store.keys() == ["a"]


def test_clear_blocked_inside_transaction(store):
    store.begin()
    with pytest.raises(TransactionError):
        store.clear()
    store.rollback()


def test_commit_without_begin_raises(store):
    with pytest.raises(TransactionError):
        store.commit()


def test_rollback_without_begin_raises(store):
    with pytest.raises(TransactionError):
        store.rollback()


def test_context_manager_commits(store):
    with store.transaction() as txn:
        txn.set("a", "1")
        txn.set("b", "2")
    assert store.get("a") == "1"
    assert store.get("b") == "2"


def test_context_manager_rolls_back_on_error(store):
    with pytest.raises(RuntimeError):
        with store.transaction() as txn:
            txn.set("a", "1")
            raise RuntimeError("boom")
    assert store.get("a") is None


def test_ttl_write_inside_transaction(clock):
    store = Store(clock=clock)
    store.begin()
    store.set("k", "v", ttl=10)
    clock.advance(20)
    store.commit()
    assert store.get("k") is None


def test_expired_write_skipped_on_commit(clock):
    store = Store(clock=clock)
    store.begin()
    store.set("k", "v", ttl=5)
    clock.advance(10)
    store.commit()
    assert store.exists("k") is False


def test_transaction_preserves_lru_refresh_outside(clock):
    store = Store(clock=clock, max_entries=2)
    store.set("a", "1")
    store.set("b", "2")
    store.get("a")
    store.set("c", "3")
    store.begin()
    store.set("d", "4")
    store.commit()
    assert store.keys() == ["c", "d"]
