"""Explicit SQLite policy for a serial, local-file fixture."""
import sqlite3
import os
from pathlib import Path


def connect(database, *, uri=False, memory=False, initialize=False, max_pages=None):
    options = {"timeout": 3, "uri": uri, "isolation_level": "DEFERRED"}
    if hasattr(sqlite3, "LEGACY_TRANSACTION_CONTROL"):
        options["autocommit"] = sqlite3.LEGACY_TRANSACTION_CONTROL
    conn = sqlite3.connect(database, **options)
    try:
        if initialize:
            mode = conn.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
        else:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        if mode != ("memory" if memory else "delete"):
            raise sqlite3.OperationalError("fixture requires its declared rollback-journal profile")
        conn.execute("PRAGMA synchronous=EXTRA")
        if conn.execute("PRAGMA synchronous").fetchone()[0] != 3:
            raise sqlite3.OperationalError("SQLite did not apply synchronous=EXTRA")
        if conn.execute("PRAGMA busy_timeout").fetchone()[0] != 3000:
            raise sqlite3.OperationalError("SQLite did not apply the busy deadline")
        if max_pages is not None:
            if type(max_pages) is not int or not 1 <= max_pages <= 2147483646:
                raise ValueError("max_pages must be a positive bounded integer")
            actual = conn.execute("PRAGMA max_page_count=" + str(max_pages)).fetchone()[0]
            if actual != max_pages:
                raise sqlite3.OperationalError("capacity limit is below the current database size")
        return conn
    except BaseException:
        conn.close()
        raise


def error_record(error):
    return {"type": type(error).__name__, "message": str(error),
            "os_errno": getattr(error, "errno", None),
            "sqlite_code": getattr(error, "sqlite_errorcode", None),
            "sqlite_name": getattr(error, "sqlite_errorname", None)}


def sync_receipt_directory(database):
    """Do not resolve an indeterminate receipt through an unsynchronized read."""
    fd = os.open(Path(database).parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
