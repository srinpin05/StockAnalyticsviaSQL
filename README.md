# Stock Analytics via SQL

A SQL-first pipeline that pulls historical OHLCV data from yfinance into PostgreSQL, computes Bollinger Bands, rolling volatility, VWAP, and momentum with window functions, and serves the results through a FastAPI endpoint and a Chart.js dashboard. Indicator values are materialized into a single `signals` table and refreshed by a nightly shell pipeline.

## How to run

### 1. Prerequisites

- macOS (or any Unix-like system with `bash`, `psql`, and `python3`)
- PostgreSQL installed and running locally (the project assumes `postgresql://localhost/stock_analytics`)
- Python 3.10+ with a virtualenv at `venv/`

### 2. Create the database and schema

```bash
createdb stock_analytics
psql stock_analytics -f initIialization_sqlfiles/schema.sql
```

This drops and recreates `tickers`, `ohlcv`, and `signals`.

### 3. Install Python dependencies (first time only)

```bash
python3 -m venv venv
source venv/bin/activate
pip install yfinance sqlalchemy pandas fastapi uvicorn
```

### 4. First-time ingestion (bulk load the default watchlist)

```bash
python3 ingestion.py --ftime
```

This pulls 5 years of OHLCV for `["AAPL", "MSFT", "NVDA", "TSLA", "SPY", "SOXL", "KORU"]` and writes rows into `ohlcv`.

### 5. Compute all indicators once

```bash
bash pipeline.sh
```

This runs `extra_ingestion.py` (a no-op for first-time setup but used by cron for daily refreshes) and executes the four metric SQL files (`vwap.sql`, `rolling_volatility.sql`, `momentum.sql`, `bollinger.sql`) against the database, populating the `signals` table. Output is appended to `logs/pipeline.log`.

### 6. Start the API server

```bash
uvicorn api_expose:app --reload
```

Server runs at `http://localhost:8000`. Auto-generated docs are at `http://localhost:8000/docs`.

### 7. Open the dashboard

Open `index.html` directly in a browser, or serve it with any static file server. The page calls the API at `http://localhost:8000`.

### 8. Add a new ticker at runtime

Either click `+ ADD TICKER` in the UI, or:

```bash
python3 ingestion.py --add --symbol LFVN
curl http://localhost:8000/add/LFVN
```

Both ingest the 5-year history and recompute all four indicator families for that symbol.

### 9. Remove a ticker

```bash
curl http://localhost:8000/remove/LFVN
```

Cascades the delete across `tickers`, `ohlcv`, and `signals`.

### 10. (Optional) Schedule daily refreshes

The pipeline is designed to run nightly via cron:

```bash
crontab -e
# add:
0 20 * * 1-5 /Users/srinathpinapati/Projects/StockAnalyticsviaSQL/pipeline.sh
```

This appends the latest trading day's bars via `extra_ingestion.py` and re-runs the four metric SQLs after US market close.

## Available API endpoints

| Method | Path                              | Purpose                                    |
|--------|-----------------------------------|--------------------------------------------|
| GET    | `/watchlist`                      | List all tracked tickers                   |
| GET    | `/add/{symbol}`                   | Ingest 5y + compute indicators             |
| GET    | `/remove/{symbol}`                | Cascade-delete a ticker                    |
| GET    | `/{symbol}/{period}`              | OHLCV + signals joined for last N days     |
| GET    | `/{ticker_id}/{metric}/{date}`    | Single signal value                        |

## Project layout

```
StockAnalyticsviaSQL/
├── README.md                         # this file
├── DesignChoices.md                  # rationale for stack/library choices
├── CONCEPTS.md                       # notes on SQL, indicators, gotchas
├── index.html                        # Chart.js dashboard
├── api_expose.py                     # FastAPI server
├── ingestion.py                      # main loader (--ftime, --add, --remove)
├── extra_ingestion.py                # 1-day incremental loader (used by cron)
├── pipeline.sh                       # nightly orchestration script
├── initIialization_sqlfiles/
│   ├── schema.sql                    # DDL: tickers, ohlcv, signals
│   ├── vwap.sql
│   ├── rolling_volatility.sql
│   ├── momentum.sql
│   └── bollinger.sql
└── logs/pipeline.log                 # pipeline.sh append-only output
```
