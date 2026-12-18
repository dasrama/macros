import hashlib
from datetime import date, datetime
from pathlib import Path
from typing import Union
import dateutil.parser
from fastapi import Query

from app.schemas.common import PaginationParams


def get_pagination(
    page: int = Query(default=1, ge=1, description="Page number starting at 1"),
    page_size: int = Query(default=50, ge=1, le=1000, description="Items per page"),
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


def calculate_file_hash(file_path: Union[str, Path]) -> str:
    """Calculate the SHA-256 hash of a file on disk."""
    hasher = hashlib.sha256()
    path = Path(file_path)
    with path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def parse_flexible_date(date_input: Union[str, date, datetime]) -> date:
    """
    Parse a date from diverse RBI date formats such as:
    - '2026-09-01'
    - 'September 2026' or 'Sep-26' or 'Sep-2026'
    - '01-09-2026' or '01/09/2026'
    """
    if isinstance(date_input, date) and not isinstance(date_input, datetime):
        return date_input
    if isinstance(date_input, datetime):
        return date_input.date()

    date_str = str(date_input).strip()
    parsed = dateutil.parser.parse(date_str, dayfirst=True)
    return parsed.date()
