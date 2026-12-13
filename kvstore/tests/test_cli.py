"""Tests for the CLI command handler and REPL loop."""

from __future__ import annotations

import pytest

from kvstore.cli import handle_command, main
from kvstore.store import Store


@pytest.fixture
def store():
    return Store()


def test_set_and_get(store):
    assert handle_command(store, "SET name alice") == "OK"
    assert handle_command(store, "GET name") == "alice"


def test_get_missing(store):
    assert handle_command(store, "GET nope") == "(nil)"


def test_value_with_spaces(store):
    assert handle_command(store, "SET msg 'hello world'") == "OK"
    assert handle_command(store, "GET msg") == "hello world"


def test_set_with_expiry(store):
    assert handle_command(store, "SET k v EX 10") == "OK"
    assert handle_command(store, "TTL k") == "10"


def test_set_bad_expiry(store):
    assert handle_command(store, "SET k v EX 0") == "ERR seconds must be positive"


def test_del(store):
    handle_command(store, "SET k v")
    assert handle_command(store, "DEL k") == "1"
    assert handle_command(store, "DEL k") == "0"


def test_exists(store):
    handle_command(store, "SET k v")
    assert handle_command(store, "EXISTS k") == "1"
    assert handle_command(store, "EXISTS nope") == "0"


def test_expire_command(store):
    handle_command(store, "SET k v")
    assert handle_command(store, "EXPIRE k 5") == "1"
    assert handle_command(store, "EXPIRE nope 5") == "0"


def test_keys_empty_and_full(store):
    assert handle_command(store, "KEYS") == "(empty)"
    handle_command(store, "SET b 1")
    handle_command(store, "SET a 1")
    assert handle_command(store, "KEYS") == "a b"


def test_transaction_flow(store):
    handle_command(store, "BEGIN")
    handle_command(store, "SET k v")
    assert handle_command(store, "GET k") == "v"
    handle_command(store, "ROLLBACK")
    assert handle_command(store, "GET k") == "(nil)"


def test_commit_flow(store):
    handle_command(store, "BEGIN")
    handle_command(store, "SET k v")
    assert handle_command(store, "COMMIT") == "OK"
    assert handle_command(store, "GET k") == "v"


def test_commit_without_begin(store):
    assert handle_command(store, "COMMIT").startswith("ERR ")


def test_unknown_command(store):
    assert handle_command(store, "FROB x") == "ERR unknown command: FROB"


def test_empty_line_returns_none(store):
    assert handle_command(store, "") is None
    assert handle_command(store, "   ") is None


def test_save_and_load_roundtrip(store, tmp_path):
    handle_command(store, "SET k v")
    path = str(tmp_path / "dump.json")
    assert handle_command(store, f"SAVE {path}") == "OK (1 keys)"
    other = Store()
    assert handle_command(other, f"LOAD {path}") == "OK"
    assert other.get("k") == "v"


def test_help_lists_commands(store):
    output = handle_command(store, "HELP")
    assert "SET" in output and "COMMIT" in output


def test_quit(store):
    assert handle_command(store, "QUIT") == "BYE"
    assert handle_command(store, "exit") == "BYE"


def test_unterminated_quote_parse_error(store):
    assert handle_command(store, "SET k 'unterminated").startswith("ERR parse error")


def test_repl_loop_eof(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt="": (_ for _ in ()).throw(EOFError))
    assert main([]) == 0


def test_repl_loop_quit(monkeypatch):
    lines = iter(["SET a 1", "QUIT"])
    monkeypatch.setattr("builtins.input", lambda _: next(lines))
    assert main([]) == 0
