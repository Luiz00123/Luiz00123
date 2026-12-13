# kvstore

A transactional in-memory key-value store in pure Python (standard library only),
with:

- **TTL**: keys can expire after a given number of seconds (`SET k v EX 60`, `EXPIRE`).
- **LRU eviction**: optional `max_entries` cap; the least recently used key is evicted.
- **Transactions**: `begin()` / `commit()` / `rollback()` with stacked nesting and a
  context manager (`with store.transaction(): ...`).
- **Optimistic locking**: a commit fails with `ConflictError` if a key read during
  the transaction was modified concurrently.
- **JSON persistence**: atomic snapshots that preserve remaining TTLs.
- **CLI REPL**: `python -m kvstore.cli` or the `kvstore` console script.

## Install

```bash
pip install -e .
```

## Library usage

```python
from kvstore import Store

store = Store(max_entries=1000)
store.set("user:1", "alice", ttl=60)
store.get("user:1")          # "alice"

with store.transaction():
    store.set("counter", "1")
    store.set("log", "x")
# writes applied atomically on commit
```

## CLI usage

```
$ kvstore
kvstore> SET greeting hello
OK
kvstore> GET greeting
hello
kvstore> TTL greeting
-1
kvstore> SAVE /tmp/dump.json
OK (1 keys)
```

## Tests

```bash
python -m pytest -v
```
