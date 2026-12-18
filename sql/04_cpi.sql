-- CPI indicator-specific tables: cpi_components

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
