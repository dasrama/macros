from collections.abc import Generator
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from app.config.config import settings


def _open_connection() -> psycopg.Connection:
    """Open a Psycopg 3 connection configured for Neon PgBouncer (-pooler)."""
    return psycopg.connect(
        settings.sync_database_url,
        row_factory=dict_row,
        prepare_threshold=None,
    )


def get_db() -> Generator[psycopg.Connection, None, None]:
    """FastAPI dependency providing a Psycopg 3 connection with automatic cleanup."""
    conn = _open_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_connection() -> Generator[psycopg.Connection, None, None]:
    """Context manager for background tasks and CLI scripts."""
    conn = _open_connection()
    try:
        yield conn
    finally:
        conn.close()
