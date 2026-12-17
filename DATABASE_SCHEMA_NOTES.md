# Database Schema Notes (PostgreSQL / Neon)

Reference DDL for all 7 tables, indexes, constraints, and triggers in `rbi-india-explained`, preserved for building the database directly with **Psycopg 3** or any future migration tool.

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

---

## 2. Full PostgreSQL DDL

```sql
-- 1. categories
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    slug VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. sources
CREATE TABLE IF NOT EXISTS sources (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    code VARCHAR(50) NOT NULL UNIQUE,
    base_url VARCHAR(500) NOT NULL,
    description TEXT,
    source_type VARCHAR(50) NOT NULL DEFAULT 'EXCEL_DOWNLOAD',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. indicators
CREATE TABLE IF NOT EXISTS indicators (
    id SERIAL PRIMARY KEY,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    code VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    frequency VARCHAR(20) NOT NULL DEFAULT 'MONTHLY',
    units VARCHAR(50) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    latest_value_date DATE,
    latest_value DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_indicators_category_id ON indicators(category_id);
CREATE INDEX IF NOT EXISTS ix_indicators_source_id ON indicators(source_id);

-- 4. downloaded_files
CREATE TABLE IF NOT EXISTS downloaded_files (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES sources(id) ON DELETE SET NULL,
    indicator_id INTEGER REFERENCES indicators(id) ON DELETE SET NULL,
    source_url VARCHAR(1000) NOT NULL,
    file_path VARCHAR(1000) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_format VARCHAR(20) NOT NULL DEFAULT 'XLSX',
    file_size_bytes BIGINT,
    file_hash VARCHAR(64) NOT NULL,
    download_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status VARCHAR(30) NOT NULL DEFAULT 'DOWNLOADED',
    error_message TEXT,
    metadata_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_downloaded_files_source_id ON downloaded_files(source_id);
CREATE INDEX IF NOT EXISTS ix_downloaded_files_indicator_id ON downloaded_files(indicator_id);
CREATE INDEX IF NOT EXISTS ix_downloaded_files_file_hash ON downloaded_files(file_hash);

-- 5. scraper_jobs
CREATE TABLE IF NOT EXISTS scraper_jobs (
    id SERIAL PRIMARY KEY,
    indicator_id INTEGER REFERENCES indicators(id) ON DELETE SET NULL,
    downloaded_file_id INTEGER REFERENCES downloaded_files(id) ON DELETE SET NULL,
    job_type VARCHAR(50) NOT NULL DEFAULT 'SCHEDULED',
    status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    records_extracted INTEGER NOT NULL DEFAULT 0,
    records_inserted INTEGER NOT NULL DEFAULT 0,
    records_updated INTEGER NOT NULL DEFAULT 0,
    records_skipped INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    log_summary TEXT,
    metadata_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_scraper_jobs_indicator_id ON scraper_jobs(indicator_id);
CREATE INDEX IF NOT EXISTS ix_scraper_jobs_downloaded_file_id ON scraper_jobs(downloaded_file_id);
CREATE INDEX IF NOT EXISTS ix_scraper_jobs_status ON scraper_jobs(status);

-- 6. indicator_values
CREATE TABLE IF NOT EXISTS indicator_values (
    id SERIAL PRIMARY KEY,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    downloaded_file_id INTEGER REFERENCES downloaded_files(id) ON DELETE SET NULL,
    value_date DATE NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    units VARCHAR(50),
    is_provisional BOOLEAN NOT NULL DEFAULT FALSE,
    is_revised BOOLEAN NOT NULL DEFAULT FALSE,
    revision_number INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    yoy_change_pct DOUBLE PRECISION,
    metadata_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_value_indicator_date_status UNIQUE (indicator_id, value_date, status)
);
CREATE INDEX IF NOT EXISTS ix_val_indicator_date ON indicator_values(indicator_id, value_date);
CREATE INDEX IF NOT EXISTS ix_val_indicator_status_date ON indicator_values(indicator_id, status, value_date);
CREATE INDEX IF NOT EXISTS ix_indicator_values_downloaded_file_id ON indicator_values(downloaded_file_id);

-- Optimized Covering Index for Chart Queries
CREATE INDEX IF NOT EXISTS idx_indicator_values_chart_covering
    ON indicator_values (indicator_id, value_date)
    INCLUDE (value, yoy_change_pct, is_provisional, is_revised)
    WHERE status = 'ACTIVE';

-- 7. audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    indicator_value_id INTEGER REFERENCES indicator_values(id) ON DELETE SET NULL,
    downloaded_file_id INTEGER REFERENCES downloaded_files(id) ON DELETE SET NULL,
    value_date DATE NOT NULL,
    previous_value DOUBLE PRECISION NOT NULL,
    new_value DOUBLE PRECISION NOT NULL,
    value_difference DOUBLE PRECISION,
    pct_change DOUBLE PRECISION,
    revision_reason VARCHAR(255),
    revision_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_indicator_id ON audit_logs(indicator_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_indicator_value_id ON audit_logs(indicator_value_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_value_date ON audit_logs(value_date);

-- 8. cpi_components
CREATE TABLE IF NOT EXISTS cpi_components (
    id SERIAL PRIMARY KEY,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    downloaded_file_id INTEGER REFERENCES downloaded_files(id) ON DELETE SET NULL,
    component_name VARCHAR(255) NOT NULL,
    basket_weight DOUBLE PRECISION NOT NULL,
    month_date DATE NOT NULL,
    cpi_index DOUBLE PRECISION,
    yoy_inflation_pct DOUBLE PRECISION,
    is_provisional BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_cpi_comp_ind_name_month UNIQUE (indicator_id, component_name, month_date)
);
CREATE INDEX IF NOT EXISTS idx_cpi_components_lookup
    ON cpi_components (indicator_id, month_date, component_name);
```

---

## 3. Automatic Audit Trigger (PostgreSQL)

```sql
CREATE OR REPLACE FUNCTION trg_log_audit_log_fn()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.value IS DISTINCT FROM NEW.value THEN
        INSERT INTO audit_logs (
            indicator_id,
            indicator_value_id,
            downloaded_file_id,
            value_date,
            previous_value,
            new_value,
            value_difference,
            pct_change,
            revision_reason,
            revision_timestamp,
            created_at,
            updated_at
        ) VALUES (
            OLD.indicator_id,
            OLD.id,
            NEW.downloaded_file_id,
            OLD.value_date,
            OLD.value,
            NEW.value,
            NEW.value - OLD.value,
            CASE WHEN OLD.value <> 0 THEN ((NEW.value - OLD.value) / OLD.value) * 100.0 ELSE NULL END,
            'Automatic database trigger audit',
            NOW(),
            NOW(),
            NOW()
        );
        NEW.is_revised := TRUE;
        NEW.revision_number := OLD.revision_number + 1;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_log_audit_log ON indicator_values;
CREATE TRIGGER trg_log_audit_log
BEFORE UPDATE ON indicator_values
FOR EACH ROW
EXECUTE FUNCTION trg_log_audit_log_fn();
```
