# RBI India Economic Indicators Dashboard — Backend API

An enterprise-ready backend designed to ingest, normalize, track revisions, and serve official Reserve Bank of India (RBI) economic indicators (such as CPI Inflation, USD/INR Forex Rates, UPI Volumes, and Monetary Policy metrics) to power public-facing dashboards and reports.

---

## Streamlined Architecture

The backend adopts a maintainable, clean layout designed to avoid micro-file sprawl and circular import boilerplate:

```
rbi-india-explained/
├── app/
│   ├── routes/
│   │   ├── deps.py               # DB session and pagination dependencies
│   │   ├── indicators.py         # Categories, Sources & Indicators (FR-15, FR-20)
│   │   ├── charts.py             # Chart series (FR-16), Values & History (FR-13)
│   │   └── scraper.py            # RBI Scraper runs, jobs & files (FR-5, FR-7)
│   ├── config/
│   │   ├── config.py             # Neon PostgreSQL & Object Storage configuration
│   │   ├── database.py           # Neon PgBouncer pooler engine & SessionLocal setup
│   │   └── logging.py            # Structured console logging
│   ├── ingestion/
│   │   ├── base.py               # Downloader & Parser abstract interfaces
│   │   └── pipeline.py           # Ingestion pipeline with deduplication (FR-6)
│   ├── models.py                 # Core SQLAlchemy models (all 7 tables)
│   ├── schemas.py                # Pydantic v2 schemas with PaginatedResponse helper
│   ├── services.py               # IndicatorService, ChartService, ScraperService
│   ├── utils.py                  # SHA-256 hashing & date normalization
│   └── main.py                   # FastAPI app entrypoint with CORS & lifespan hooks
├── alembic/                      # Database migrations (Neon PostgreSQL)
│   └── versions/
├── scripts/
│   └── seed_initial_data.py      # Idempotent seeder for categories, sources & MVP metrics
├── .env.example                  # Environment configuration template
└── requirements.txt              # Project dependencies
```

---

## Core Database Schema

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `categories` | Groups indicators (Inflation, Forex, Payments, etc.) | `id`, `name`, `slug`, `display_order` |
| `sources` | Official sources (RBI DBIE, RBI Bulletin, NPCI) | `id`, `code`, `name`, `base_url`, `source_type` |
| `indicators` | Metadata for each tracked metric | `id`, `category_id`, `source_id`, `code`, `slug`, `frequency`, `units`, `latest_value` |
| `downloaded_files` | Downloaded file audit log with hash deduplication | `id`, `indicator_id`, `source_url`, `file_path`, `file_hash`, `download_timestamp` |
| `indicator_values` | Cleaned, normalized time-series data points | `id`, `indicator_id`, `observation_date`, `value`, `yoy_change`, `status` |
| `audit_logs` | Historical audit log for value revisions | `id`, `indicator_id`, `observation_date`, `previous_value`, `new_value`, `difference` |
| `scraper_jobs` | Lifecycle tracking of scheduled/manual scraper runs | `id`, `indicator_id`, `job_type`, `status`, `records_extracted`, `records_inserted` |

---

## Quickstart

### 1. Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Neon PostgreSQL
Set your Neon database credentials in `.env` (see [NEON_AGENT_SETUP_GUIDE.md](NEON_AGENT_SETUP_GUIDE.md) for CLI setup):
```env
DATABASE_URL="postgresql+psycopg://[user]:[password]@ep-[endpoint-id]-pooler.[region].aws.neon.tech/neondb?sslmode=require"
DATABASE_DIRECT_URL="postgresql+psycopg://[user]:[password]@ep-[endpoint-id].[region].aws.neon.tech/neondb?sslmode=require"

# Optional S3-compatible Object Storage:
# S3_ENDPOINT_URL="https://[endpoint].neon.tech"
# S3_ACCESS_KEY_ID="your-access-key-id"
# S3_SECRET_ACCESS_KEY="your-secret-access-key"
```

### 3. Run Alembic Migrations
```bash
alembic upgrade head
```

### 4. Seed Initial Data
```bash
python scripts/seed_initial_data.py
```

### 5. Start Development Server
```bash
uvicorn app.main:app --reload --port 8000
```
API Documentation: **[http://localhost:8000/docs](http://localhost:8000/docs)**.

### 6. Run Selenium Statistics Collector
Collect real data from the official RBI Statistics section using headless Selenium:
```bash
# Scrape all statistics modules (CPI, Forex, Payments):
python scripts/run_selenium_statistics.py --indicator all

# Or scrape a specific indicator:
python scripts/run_selenium_statistics.py --indicator cpi
python scripts/run_selenium_statistics.py --indicator forex
python scripts/run_selenium_statistics.py --indicator payments
```

Raw files are saved in `data/raw/{indicator_slug}/{yyyy-mm-dd}/` and cleaned series in `data/processed/{indicator_slug}/`.

You can also trigger it via the REST API:
```bash
curl -X POST "http://localhost:8000/scraper/run?indicator=all"
```
