# Database Schema Notes (PostgreSQL / Neon)

Reference documentation for all 8 tables, indexes, constraints, and triggers in `rbi-india-explained`.

Executable DDL lives in:
- [`sql/01_tables.sql`](file:///Users/jalebi/rbi-india-explained/sql/01_tables.sql) — tables, foreign keys, unique constraints, and indexes
- [`sql/02_triggers.sql`](file:///Users/jalebi/rbi-india-explained/sql/02_triggers.sql) — automatic audit trigger on `indicator_values`

Run [`scripts/init_db.py`](file:///Users/jalebi/rbi-india-explained/scripts/init_db.py) to apply all `sql/*.sql` files to Neon PostgreSQL.

---

## 1. Tables Overview

| Table | Purpose | Key Constraints / Relationships |
| :--- | :--- | :--- |
| `categories` | Groups indicators (Inflation, Forex, Payments, etc.) | `UNIQUE(name)`, `UNIQUE(slug)` |
| `sources` | Official RBI data sources (DBIE, Bulletin, NPCI) | `UNIQUE(name)`, `UNIQUE(code)` |
| `indicators` | Metadata for each tracked metric | `FK category_id -> categories(id)`, `FK source_id -> sources(id)`, `UNIQUE(code)`, `UNIQUE(slug)` |
| `downloaded_files` | Downloaded Excel/CSV file audit log & SHA-256 hash | `FK source_id -> sources(id)`, `FK indicator_id -> indicators(id)` |
| `scraper_jobs` | Lifecycle tracking of manual/scheduled scraper runs | `FK indicator_id -> indicators(id)`, `FK downloaded_file_id -> downloaded_files(id)` |
| `indicator_values` | Time-series data points (`value`, `yoy_change_pct`, flags) | `FK indicator_id -> indicators(id) CASCADE`, `UNIQUE(indicator_id, value_date, status)` |
| `audit_logs` | Historical audit log for revised indicator values | `FK indicator_id -> indicators(id) CASCADE`, `FK indicator_value_id -> indicator_values(id)`, `FK downloaded_file_id -> downloaded_files(id)` |
| `cpi_components` | Division-level CPI weights, index values & YoY % | `FK indicator_id -> indicators(id) CASCADE`, `UNIQUE(indicator_id, component_name, month_date)` |
