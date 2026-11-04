from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from app.config.config import settings
from app.config.logging import logger

engine_kwargs = {"echo": False}
connect_args = {}

if settings.sync_database_url.startswith("postgres"):
    # Production Supabase PostgreSQL connection pool settings (QueuePool)
    engine_kwargs.update({
        "pool_size": 10,
        "max_overflow": 20,
        "pool_pre_ping": True,
        "pool_recycle": 300,  # Supavisor transaction pooler idle timeout is ~10 min
    })
    # Supavisor transaction pooler (port 6543) requires disabling prepared statements in psycopg3
    connect_args["prepare_threshold"] = None
    if "supabase" in settings.sync_database_url and "sslmode" not in settings.sync_database_url:
        connect_args["sslmode"] = "require"

engine = create_engine(
    settings.sync_database_url,
    connect_args=connect_args,
    **engine_kwargs
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Dependency that provides a database session and ensures cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

