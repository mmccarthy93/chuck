import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "chuck.db"

@contextmanager
def database_connection(db_path=None):
    """Open a SQLite connection and always close it."""

    if db_path is None:
        db_path = DB_PATH

    conn = sqlite3.connect(db_path)

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()