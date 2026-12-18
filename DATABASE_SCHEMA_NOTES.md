# Database Schema Notes (PostgreSQL / Neon)

Reference documentation for all 8 tables, indexes, constraints, and triggers in `rbi-india-explained`.

Executable DDL lives in `sql/` (split by feature + one SQL file per indicator):
- [`sql/01_indicators.sql`](file:///Users/jalebi/rbi-india-explained/sql/01_indicators.sql) — `categories`, `sources`, `indicators`
- [`sql/02_scraper.sql`](file:///Users/jalebi/rbi-india-explained/sql/02_scraper.sql) — `downloaded_files`, `scraper_jobs`
- [`sql/03_charts.sql`](file:///Users/jalebi/rbi-india-explained/sql/03_charts.sql) — `indicator_values`, `audit_logs`
- [`sql/04_cpi.sql`](file:///Users/jalebi/rbi-india-explained/sql/04_cpi.sql) — CPI-specific table (`cpi_components`); future indicators each get their own file (`05_forex.sql`, `06_payments.sql`, etc.)
- [`sql/99_triggers.sql`](file:///Users/jalebi/rbi-india-explained/sql/99_triggers.sql) — `indicator_values` ingestion guard (`app.ingestion_source`) and automatic audit logging (`app.revision_reason`)
- [`sql/roles.psql`](file:///Users/jalebi/rbi-india-explained/sql/roles.psql) — Neon `api_readonly` and `ingestor_role` permission setup template
- [`sql/run_all.psql`](file:///Users/jalebi/rbi-india-explained/sql/run_all.psql) — single-command `psql` `\ir` entrypoint (`psql -X -v ON_ERROR_STOP=1 -1 -f sql/run_all.psql ...`)

See [`SCHEMA_VALIDATION_NOTES.md`](file:///Users/jalebi/rbi-india-explained/SCHEMA_VALIDATION_NOTES.md) for row/schema validation behavior and future `--verify` planning.

Run [`scripts/init_db.py`](file:///Users/jalebi/rbi-india-explained/scripts/init_db.py) to apply all `sql/*.sql` files to Neon PostgreSQL.

---

## 1. Tables Overview

| Table | Purpose | Key Constraints / Relationships |
| :--- | :--- | :--- |
| `categories` | Groups indicators (Inflation, Forex, Payments, etc.) | `UNIQUE(name)`, `UNIQUE(code)` |
| `sources` | Official RBI data sources (DBIE, Bulletin, NPCI) | `UNIQUE(name)`, `UNIQUE(code)` |
| `indicators` | Metadata for each tracked metric | `FK category_id -> categories(id)`, `FK source_id -> sources(id)`, `UNIQUE(code)` |
| `downloaded_files` | Downloaded Excel/CSV file audit log & SHA-256 hash | `FK source_id -> sources(id)`, `FK indicator_id -> indicators(id)` |
| `scraper_jobs` | Lifecycle tracking of manual/scheduled scraper runs | `FK indicator_id -> indicators(id)`, `FK downloaded_file_id -> downloaded_files(id)` |
| `indicator_values` | Time-series data points (`value`, `yoy_change_pct`, flags) | `FK indicator_id -> indicators(id) CASCADE`, `UNIQUE(indicator_id, value_date, status)` |
| `audit_logs` | Historical audit log for revised indicator values | `FK indicator_id -> indicators(id) CASCADE`, `FK indicator_value_id -> indicator_values(id)`, `FK downloaded_file_id -> downloaded_files(id)` |
| `cpi_components` | Division-level CPI weights, index values & YoY % | `FK indicator_id -> indicators(id) CASCADE`, `UNIQUE(indicator_id, component_name, month_date)` |
