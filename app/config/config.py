from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "RBI India Economic Dashboard API"
    APP_ENV: str = "development"
    DEBUG: bool = True

    # Neon PostgreSQL Configuration
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/neondb"
    INGEST_DATABASE_URL: str | None = None

    # Neon / S3-Compatible Object Storage Configuration (Optional - falls back to local data/ if unset)
    S3_ENDPOINT_URL: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None
    S3_REGION: str = "auto"
    STORAGE_BUCKET_RAW: str = "rbi-raw-data"
    STORAGE_BUCKET_PROCESSED: str = "rbi-processed-data"

    # Data Storage Directories
    RAW_DATA_DIR: str = "./data/raw"
    PROCESSED_DATA_DIR: str = "./data/processed"

    # Logging
    LOG_LEVEL: str = "INFO"

    # Selenium Automation Settings (FR-2)
    SELENIUM_HEADLESS: bool = False
    SELENIUM_TIMEOUT: int = 30
    CHROME_BINARY_PATH: str = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    RBI_STATISTICS_URL: str = "https://www.rbi.org.in/scripts/statistics.aspx"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
