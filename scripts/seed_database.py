import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config.database import get_connection
from app.config.logging import logger


CATEGORIES = [
    ("Inflation & Prices", "inflation", "Consumer and wholesale price inflation metrics", 1),
    ("Foreign Exchange", "forex", "Official RBI exchange reference rates", 2),
    ("Digital Payments", "payments", "Retail and wholesale digital payment settlements", 3),
]

SOURCES = [
    (
        "RBI Monthly Bulletin",
        "RBI_BULLETIN",
        "https://www.rbi.org.in/scripts/BS_ViewBulletin.aspx",
        "Reserve Bank of India Monthly Bulletin statistical tables",
        "EXCEL_DOWNLOAD",
    ),
    (
        "RBI Reference Rates",
        "RBI_REF_RATES",
        "https://www.rbi.org.in/scripts/BS_DisplayReferenceRate.aspx",
        "RBI daily foreign exchange reference rates",
        "HTML_TABLE",
    ),
    (
        "RBI Payment Systems",
        "RBI_PAYMENTS",
        "https://www.rbi.org.in/scripts/statistics.aspx",
        "RBI payment and settlement system monthly indicators",
        "EXCEL_DOWNLOAD",
    ),
]

INDICATORS = [
    (
        "inflation",
        "RBI_BULLETIN",
        "CPI_COMBINED_GENERAL",
        "Consumer Price Index (Combined - General)",
        "cpi-combined-general",
        "All-India Consumer Price Index (Rural + Urban Combined), Table 19(c).",
        "MONTHLY",
        "Index (2024=100)",
    ),
    (
        "forex",
        "RBI_REF_RATES",
        "USD_INR_REF_RATE",
        "USD to INR Reference Rate",
        "usd-inr-reference-rate",
        "Official RBI reference exchange rate for US Dollar in Indian Rupees.",
        "DAILY",
        "INR per USD",
    ),
    (
        "payments",
        "RBI_PAYMENTS",
        "UPI_MONTHLY_VOLUME",
        "UPI & Retail Payment Volume",
        "upi-monthly-volume",
        "Monthly retail payment settlement transaction volume across UPI and NEFT.",
        "MONTHLY",
        "Lakh Transactions",
    ),
]


def seed_database() -> None:
    """Idempotently seed base categories, sources, and indicators into Neon PostgreSQL."""
    with get_connection() as db:
        with db.cursor() as cur:
            for name, slug, description, display_order in CATEGORIES:
                cur.execute(
                    """
                    INSERT INTO categories (name, slug, description, display_order)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (slug) DO NOTHING
                    """,
                    (name, slug, description, display_order),
                )

            for name, code, base_url, description, source_type in SOURCES:
                cur.execute(
                    """
                    INSERT INTO sources (name, code, base_url, description, source_type, is_active)
                    VALUES (%s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (code) DO NOTHING
                    """,
                    (name, code, base_url, description, source_type),
                )

            for cat_slug, src_code, code, name, slug, description, frequency, units in INDICATORS:
                cat_row = cur.execute("SELECT id FROM categories WHERE slug = %s", (cat_slug,)).fetchone()
                src_row = cur.execute("SELECT id FROM sources WHERE code = %s", (src_code,)).fetchone()
                cur.execute(
                    """
                    INSERT INTO indicators (
                        category_id, source_id, code, name, slug, description, frequency, units, is_active
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)
                    ON CONFLICT (code) DO NOTHING
                    """,
                    (
                        cat_row["id"] if cat_row else None,
                        src_row["id"] if src_row else None,
                        code,
                        name,
                        slug,
                        description,
                        frequency,
                        units,
                    ),
                )

        db.commit()
    logger.info("Database seeded successfully with base categories, sources, and indicators.")


if __name__ == "__main__":
    seed_database()
