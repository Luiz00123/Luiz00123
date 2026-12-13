"""Interactive REPL for kvstore.

Supported commands::

    SET key value [EX seconds]
    GET key
    DEL key
    EXISTS key
    TTL key
    EXPIRE key seconds
    KEYS
    CLEAR
    BEGIN
    COMMIT
    ROLLBACK
    SAVE path
    LOAD path
    QUIT | EXIT
"""

from __future__ import annotations

import shlex
import sys

from .errors import KVStoreError
from .persistence import load, save
from .store import Store

BANNER = "kvstore REPL - type HELP for commands"


def handle_command(store: Store, line: str) -> str | None:
    """Execute one command line and return its output (None for silence)."""
    line = line.strip()
    if not line:
        return None
    try:
        parts = shlex.split(line)
    except ValueError as exc:
        return f"ERR parse error: {exc}"
    cmd = parts[0].upper()

    try:
        if cmd in ("QUIT", "EXIT"):
            return "BYE"
        if cmd == "HELP":
            return __doc__.strip()
        if cmd == "SET":
            if len(parts) not in (3, 5):
                return "ERR usage: SET key value [EX seconds]"
            ttl = None
            if len(parts) == 5:
                if parts[3].upper() != "EX":
                    return "ERR usage: SET key value [EX seconds]"
                ttl = _to_number(parts[4])
            store.set(parts[1], parts[2], ttl=ttl)
            return "OK"
        if cmd == "GET":
            _need(parts, 2)
            value = store.get(parts[1])
            return "(nil)" if value is None else str(value)
        if cmd == "DEL":
            _need(parts, 2)
            return "1" if store.delete(parts[1]) else "0"
        if cmd == "EXISTS":
            _need(parts, 2)
            return "1" if store.exists(parts[1]) else "0"
        if cmd == "TTL":
            _need(parts, 2)
            return str(store.ttl(parts[1]))
        if cmd == "EXPIRE":
            _need(parts, 3)
            ok = store.expire(parts[1], _to_number(parts[2]))
            return "1" if ok else "0"
        if cmd == "KEYS":
            _need(parts, 1)
            keys = store.keys()
            return " ".join(keys) if keys else "(empty)"
        if cmd == "CLEAR":
            _need(parts, 1)
            store.clear()
            return "OK"
        if cmd == "BEGIN":
            _need(parts, 1)
            store.begin()
            return "OK"
        if cmd == "COMMIT":
            _need(parts, 1)
            store.commit()
            return "OK"
        if cmd == "ROLLBACK":
            _need(parts, 1)
            store.rollback()
            return "OK"
        if cmd == "SAVE":
            _need(parts, 2)
            count = save(store, parts[1])
            return f"OK ({count} keys)"
        if cmd == "LOAD":
            _need(parts, 2)
            load(parts[1], store)
            return "OK"
        return f"ERR unknown command: {cmd}"
    except KVStoreError as exc:
        return f"ERR {exc}"
    except ValueError as exc:
        return f"ERR {exc}"


def _need(parts: list[str], count: int) -> None:
    if len(parts) != count:
        raise ValueError(f"expected {count - 1} argument(s), got {len(parts) - 1}")


def _to_number(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise ValueError("seconds must be positive")
    return value


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    store = Store()
    if argv:
        handle_command(store, "LOAD " + argv[0])
    print(BANNER)
    while True:
        try:
            line = input("kvstore> ")
        except EOFError:
            break
        output = handle_command(store, line)
        if output == "BYE":
            break
        if output is not None:
            print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
