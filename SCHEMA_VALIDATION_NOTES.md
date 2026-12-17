# Schema & Insert Validation Notes

Reference guide for how `rbi-india-explained` validates data on insert, what happens when SQL and Pydantic schemas drift, and how to implement automated pre-flight verification (`--verify`) later.

---

## 1. How Row Validation Works on Every Insert

`ChartService.bulk_upsert_values` does **not** run a separate `SELECT` per row. Instead, validation happens in layers:

1. **Pydantic Input Validation (`ValueCreate`, `CpiComponentCreate`)**:
   - Validates types (`date`, `float`, `int`), required fields, and defaults before any SQL executes.
2. **Parent Foreign-Key Check (`IndicatorService.get_indicator_by_code`)**:
   - Confirms the indicator row exists in `indicators` before inserting child rows into `indicator_values` or `cpi_components`.
3. **File Hash Deduplication (`ScraperService.get_downloaded_file_by_hash`)**:
   - Checks `downloaded_files.file_hash` (SHA-256) so re-running the same Excel file reuses the existing `downloaded_files` row.
4. **Batch Existing-Row Lookup**:
   - Queries `indicator_values` once per batch (`WHERE indicator_id = ANY(%s) AND value_date = ANY(%s) AND status = 'ACTIVE'`) to detect whether each incoming row is new (`inserted`), changed (`revised` → logged to `audit_logs`), or unchanged (`skipped`).
5. **PostgreSQL Constraints (`UNIQUE` + `ON CONFLICT DO UPDATE`)**:
   - `indicator_values`: `UNIQUE (indicator_id, value_date, status)`
   - `cpi_components`: `UNIQUE (indicator_id, component_name, month_date)`
   - Prevents duplicate rows even under concurrent runs.

---

## 2. What Happens When SQL and Pydantic Drift

Because Psycopg 3 executes raw SQL (no ORM), schema drift behaves as follows:

| Drift Scenario | On `INSERT` | On `SELECT` / API Response |
| :--- | :--- | :--- |
| **SQL column added as `NOT NULL` (no `DEFAULT`), missing in Pydantic** | **Raises `NotNullViolation`** (PostgreSQL rejects insert) | Not reached / unaffected |
| **SQL column added as nullable or with `DEFAULT`, missing in Pydantic** | **No error** (uses `NULL` or `DEFAULT`) | **No error** (Pydantic v2 ignores extra dict keys by default; field is omitted from JSON) |
| **Pydantic field added, missing in SQL / Neon** | **Raises `UndefinedColumn`** if referenced in `INSERT` | **Raises `ValidationError`** if required on `*Response` schema |

---

## 3. Future Plan: Automated `--verify` Pre-Flight Check

When ready to implement automated verification in `scripts/init_db.py --verify`:

### Step A: Check Neon vs. `sql/*.sql`
1. Parse `CREATE TABLE IF NOT EXISTS <table> (...)` blocks from `sql/*.sql` to build `{table_name: expected_columns}`.
2. Query Neon:
   ```sql
   SELECT table_name, column_name
   FROM information_schema.columns
   WHERE table_schema = 'public';
   ```
3. Flag any missing tables or missing columns in Neon and exit non-zero.

### Step B: Check `sql/*.sql` vs. Pydantic `*Response` Schemas
Map each table to its Pydantic response schema and compare `model_fields.keys()` against the SQL columns:
- `categories` ↔ `CategoryResponse`
- `sources` ↔ `SourceResponse`
- `indicators` ↔ `IndicatorResponse`
- `downloaded_files` ↔ `DownloadedFileResponse`
- `scraper_jobs` ↔ `ScraperJobResponse`
- `indicator_values` ↔ `ValueResponse`
- `audit_logs` ↔ `AuditLogResponse`
- `cpi_components` ↔ `CpiComponentResponse`

Flag any column present in SQL but missing from Pydantic (or vice versa) so drift is caught before runtime.
