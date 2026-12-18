-- Scraper feature tables: downloaded_files, scraper_jobs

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
