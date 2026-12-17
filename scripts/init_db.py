import argparse
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config.database import get_connection
from app.config.logging import logger

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def resolve_sql_files(sql_file: Optional[Path] = None) -> list[Path]:
    """Return a single requested .sql file or all .sql files in sql/ sorted by name."""
    if sql_file is not None:
        if not sql_file.exists():
            raise FileNotFoundError(f"SQL file not found: {sql_file}")
        return [sql_file]

    if not SQL_DIR.exists():
        raise FileNotFoundError(f"SQL directory not found: {SQL_DIR}")

    files = sorted(p for p in SQL_DIR.glob("*.sql") if p.is_file())
    if not files:
        raise FileNotFoundError(f"No .sql files found in {SQL_DIR}")
    return files


def init_db(sql_file: Optional[Path] = None) -> list[str]:
    """Execute SQL files from sql/ against Neon PostgreSQL and return public table names."""
    sql_files = resolve_sql_files(sql_file)

    with get_connection() as db:
        for path in sql_files:
            sql_text = path.read_text(encoding="utf-8").strip()
            if not sql_text:
                continue
            logger.info(f"Executing SQL file: {path.name}")
            db.execute(sql_text)
        db.commit()

        rows = db.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        ).fetchall()

    tables = [row["tablename"] for row in rows]
    logger.info(f"Neon schema initialized. Public tables ({len(tables)}): {', '.join(tables)}")
    return tables


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize Neon PostgreSQL schema from sql/*.sql.")
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Optional path to a single .sql file to execute instead of all sql/*.sql files",
    )
    args = parser.parse_args()

    created_tables = init_db(args.file)
    print(f"Initialized {len(created_tables)} public tables in Neon: {', '.join(created_tables)}")


if __name__ == "__main__":
    main()
