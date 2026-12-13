"""Tests for JSON persistence."""

from __future__ import annotations

import json

import pytest

from kvstore.persistence import load, save
from kvstore.store import Store
from tests.conftest import FakeClock


def test_roundtrip_preserves_values(tmp_path):
    store = Store()
    store.set("a", "1")
    store.set("b", {"nested": [1, 2]})
    path = str(tmp_path / "dump.json")
    assert save(store, path) == 2
    restored = load(path)
    assert restored.get("a") == "1"
    assert restored.get("b") == {"nested": [1, 2]}


def test_roundtrip_into_existing_store_merges(tmp_path):
    store = Store()
    store.set("a", "1")
    path = str(tmp_path / "dump.json")
    save(store, path)
    store.clear()
    store.set("c", "3")
    load(path, store)
    assert store.keys() == ["a", "c"]


def test_roundtrip_preserves_remaining_ttl(tmp_path):
    clock = FakeClock()
    store = Store(clock=clock)
    store.set("temp", "v", ttl=100)
    path = str(tmp_path / "dump.json")
    save(store, path)
    clock.advance(40)
    restored = load(path, clock=clock)
    assert restored.ttl("temp") == 60
    clock.advance(61)
    assert restored.get("temp") is None


def test_key_already_expired_not_saved(tmp_path):
    clock = FakeClock()
    store = Store(clock=clock)
    store.set("dead", "v", ttl=5)
    clock.advance(10)
    path = str(tmp_path / "dump.json")
    assert save(store, path) == 0
    restored = load(path)
    assert restored.keys() == []


def test_expired_between_save_and_load_skipped(tmp_path):
    clock = FakeClock()
    store = Store(clock=clock)
    store.set("temp", "v", ttl=5)
    path = str(tmp_path / "dump.json")
    save(store, path)
    clock.advance(10)
    restored = load(path, clock=clock)
    assert restored.keys() == []


def test_snapshot_is_valid_json_with_version(tmp_path):
    store = Store()
    store.set("k", "v")
    path = str(tmp_path / "dump.json")
    save(store, path)
    with open(path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    assert payload["version"] == 1
    assert "saved_at" in payload
    assert payload["entries"]["k"]["value"] == "v"


def test_save_creates_missing_directories(tmp_path):
    store = Store()
    store.set("k", "v")
    path = str(tmp_path / "sub" / "dir" / "dump.json")
    assert save(store, path) == 1


def test_save_is_atomic_no_tmp_files_left(tmp_path):
    store = Store()
    store.set("k", "v")
    path = tmp_path / "dump.json"
    save(store, str(path))
    leftovers = [p.name for p in tmp_path.iterdir() if p.name != "dump.json"]
    assert leftovers == []


def test_load_invalid_file_raises(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load(str(path))


def test_load_non_snapshot_json_raises(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load(str(path))


def test_load_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(str(tmp_path / "nope.json"))
