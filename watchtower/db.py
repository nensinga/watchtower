"""All watchers and the outbox share one SQLite file, each through its own connection.

Connections run in autocommit mode, so no watcher keeps a write lock open while another part (such as the
outbox) needs to write. WAL mode lets them read while one of them writes.
"""
import sqlite3


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(str(path), timeout=30, isolation_level=None)
    if str(path) != ":memory:":
        db.execute("pragma journal_mode=wal")
    return db
