from collections.abc import Generator
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from app.config.config import settings


def _open_connection(use_ingest: bool = False) -> psycopg.Connection:
    """Open a Psycopg 3 connection configured for Neon PgBouncer (-pooler)."""
    dsn = settings.ingest_database_url if use_ingest else settings.sync_database_url
    return psycopg.connect(
        dsn,
        row_factory=dict_row,
        prepare_threshold=None,
    )


def get_db() -> Generator[psycopg.Connection, None, None]:
    """FastAPI dependency providing a read-only Psycopg 3 connection with automatic cleanup."""
    conn = _open_connection(use_ingest=False)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_connection() -> Generator[psycopg.Connection, None, None]:
    """Context manager for CLI ingestion scripts using ingest_database_url."""
    conn = _open_connection(use_ingest=True)
    try:
        yield conn
    finally:
        conn.close()
