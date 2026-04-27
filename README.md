<<<<<<< HEAD
# AI-FRAUD-DETECTION-SYSTEM
=======
# SentinelRupee AI Fraud Detection System

Full-stack AI fraud detection platform built with Python, Django, HTML/CSS/JS, SQLite, and a hybrid ML + rules fraud engine focused on Indian payments.

## Core Features

- Hybrid fraud detection:
  - Supervised model: `XGBoostClassifier`
  - Anomaly model: `IsolationForest`
  - Explainable rules: velocity, amount spike, new device, geo mismatch, repeated failures, risky merchant, international pattern
  - Final risk score with bands: `Low`, `Medium`, `High`
- INR-first platform:
  - Currency fixed to `₹` and Indian number formatting
- Full analyst workflow:
  - Dashboard KPIs and fraud trend chart
  - Dedicated Admin Control Tower page at `/admin-panel/`
  - CSV and API transaction ingestion
  - Real-time scoring and re-scoring
  - OpenAI-powered AI analyst brief on score detail pages
  - In-app alerts with immutable audit logs
  - End-to-end case management with assignment, notes, evidence summary, and outcomes
- Admin side:
  - Enhanced Django admin for users, models, transactions, alerts, score events, and case data
- Modern UI:
  - Glassmorphism fintech theme
  - Dark/light mode toggle with persistence
  - Responsive layouts and creative motion effects (floating orbs, reveal animations, pulse risk badges, KPI count-up)
- Delivery:
  - Local run + Docker Compose
  - Portable container run with no host-side Python or pip

## API Endpoints

- `POST /api/v1/transactions/ingest`
- `POST /api/v1/transactions/score`
- `POST /api/v1/transactions/upload-csv`
- `GET /api/v1/alerts`
- `PATCH /api/v1/alerts/{id}`
- `GET /api/v1/cases`
- `PATCH /api/v1/cases/{id}`
- `GET /api/v1/models/active`

## API Key Access

The project now supports a project-level API key from `.env`.

- Header: `X-API-Key`
- Example:
  ```bash
  curl -X POST http://127.0.0.1:8000/api/v1/transactions/ingest \
    -H "Content-Type: application/json" \
    -H "X-API-Key: your-project-api-key" \
    -d "{\"external_id\":\"TXN-1001\",\"customer_id\":\"CUST-1001\",\"amount\":\"2500\",\"currency\":\"INR\",\"channel\":\"UPI\",\"merchant\":\"FreshBasket\",\"merchant_category\":\"GROCERY\",\"state\":\"Maharashtra\",\"city\":\"Mumbai\",\"ip_address\":\"10.10.10.10\",\"device_id\":\"DEV-1001\",\"is_international\":false,\"previous_failed_attempts\":0,\"status\":\"SUCCESS\",\"transaction_time\":\"2026-04-17T10:30:00+05:30\"}"
  ```

## OpenAI Analyst Brief

The project now supports an OpenAI-backed analyst copilot using `.env`.

- Env keys:
  - `OPENAI_API_KEY=...`
  - `OPENAI_MODEL=gpt-5.4-mini`
- Usage:
  1. Open any score detail page from dashboard history.
  2. Click `Generate AI Analyst Brief`.
  3. The app sends the score event context to OpenAI and renders a concise investigation summary for the analyst.

## CSV Ingestion Samples

Ready-to-use files are available in `data/`:

- `sample_transactions_clean_batch.csv` (mostly low-risk normal behavior)
- `sample_transactions_high_risk_batch.csv` (high-risk patterns)
- `sample_transactions_mixed_batch.csv` (mixed low/high traffic)
- `sample_transactions_with_errors.csv` (for validation testing)

CSV ingestion now provides row-level validation and summary:

- `total_rows`, `processed_rows`, `failed_rows`, `skipped_blank_rows`
- unknown/extra column detection
- row error previews on the Transactions page and API response

## Run Anywhere (No Pip / No Local Python)

This project can run without installing `pip`, a virtual environment, or Python on the host machine.

Requirement:
- Docker Desktop or Docker Engine installed on the machine

Start options:
- Windows:
  ```bat
  run-anywhere.bat
  ```
- Windows PowerShell:
  ```powershell
  .\run-anywhere.ps1
  ```
- Linux / macOS:
  ```bash
  chmod +x run-anywhere.sh
  ./run-anywhere.sh
  ```
- Direct Docker Compose:
  ```bash
  docker compose up --build
  ```

Open:
- App: `http://127.0.0.1:8000`
- Django admin: `http://127.0.0.1:8000/admin/`

Stop:
- Windows:
  ```bat
  stop-anywhere.bat
  ```
- Windows PowerShell:
  ```powershell
  .\stop-anywhere.ps1
  ```
- Linux / macOS:
  ```bash
  chmod +x stop-anywhere.sh
  ./stop-anywhere.sh
  ```

Notes:
- Database and runtime files persist in Docker volumes.
- The bundled SQLite database is copied automatically on first run.
- The bundled fraud model store is copied automatically on first run.
- No host `pip install -r requirements.txt` is needed for this mode.

## Quick Start (Local Python)

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Review `.env`:
   ```bash
   PROJECT_API_KEY=...
   OPENAI_API_KEY=...
   ```
3. Run migrations:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```
4. Create superuser:
   ```bash
   python manage.py createsuperuser
   ```
5. Generate sample data and train model:
   ```bash
   python manage.py generate_sample_data --rows 1200 --load-db
   python manage.py train_model --csv data/sample_transactions_india.csv
   ```
6. Run server:
   ```bash
   python manage.py runserver
   ```

## Docker Details

- App server runs through `gunicorn`
- Startup automatically applies migrations
- SQLite runtime database is persisted in a Docker volume
- Fraud model files are persisted in the runtime volume

## Management Commands

- `python manage.py generate_sample_data --rows 1200 --seed 42 --load-db`
- `python manage.py train_model --csv data/sample_transactions_india.csv`
- `python manage.py retrain_model --min-samples 300`

## Default Roles

- `admin`: full access (Django admin + analyst surfaces)
- `analyst`: dashboard, transactions, alerts, cases, and APIs
>>>>>>> 03103d4 (AI FRAUD DETECTION SYSTEM)
