-- Charts & values feature tables: indicator_values, audit_logs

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
