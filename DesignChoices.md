# Design Choices

The reasoning behind each significant technology and pattern decision in this project.

---

## Storage: PostgreSQL

**Alternatives considered:** DuckDB, SQLite, MySQL, TimescaleDB, ClickHouse.

**Why Postgres wins for this project:**

- **First-class window functions.** Bollinger Bands, rolling volatility, VWAP, and 20-day momentum all require `OVER (...)` clauses with `ROWS BETWEEN … PRECEDING AND CURRENT ROW` and `WINDOW w AS (…)` named windows. Postgres has mature, performant, well-documented support for all of these — including named windows, which DuckDB and SQLite also support but with subtler semantic edge cases around frame exclusion.
- **Numeric types match the use case.** `NUMERIC(12, 3)` for prices and `NUMERIC(15, 0)` for volume give us exact decimal arithmetic (no floating-point drift) without reaching for `DOUBLE PRECISION`. `BIGINT` and `SERIAL` are first-class.
- **Local-only deployment is trivial.** `brew install postgresql` and `createdb stock_analytics` are two commands. TimescaleDB and ClickHouse require more setup and are tuned for very different workloads (high-cardinality time series at millions of rows/sec — not this).
- **Free and ubiquitous.** Every contributor already has it or can install it in under a minute.

**Why not DuckDB:** better for single-user analytical notebooks on a local file, but this project needs the data to outlive a single process so a FastAPI server and a nightly cron job can both hit the same state. DuckDB's single-writer model makes the cron flow awkward.

**Why not SQLite:** lacks the rich window-function support we use, and its single-file format makes concurrent reads from the API and writes from the pipeline uncomfortable.

---

## Computation: SQL window functions, not pandas

**Alternatives considered:** pandas + NumPy, Polars, pure Python.

**Why SQL for the metrics:**

- **The compute belongs with the data.** Each indicator is a pure function of one (or two) columns over a window. Pushing the work into the database means we never ship a 1.3M-row DataFrame from Postgres to Python just to compute a 20-day SMA.
- **Declarative & reviewable.** `VWAP.sql` is 9 lines and reads like the math. The same calculation in pandas would be a `groupby().rolling(20).apply(...)` lambda — easier to get subtly wrong, harder to audit.
- **Reusable across languages.** The same SQL powers the cron refresh, the API endpoint, and ad-hoc `psql` queries. A pandas function is locked to one runtime.
- **Window definitions are written once, used many times.** Postgres' `WINDOW w AS (PARTITION BY ticker_id ORDER BY trade_date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW)` is referenced four times in `bollinger.sql` instead of restated.

**Trade-off accepted:** debugging SQL is harder than debugging Python, and Postgres window functions don't expose intermediate state as nicely as pandas. We accept that because the alternative — moving the data to Python — is the wrong direction for this workload.

---

## Schema pattern: one wide `signals` table with a discriminator column

**Alternatives considered:** one table per metric (`vwap`, `momentum`, `bollinger_up`, etc.), one table per metric with separate columns, JSONB blob per bar.

**Why the wide table with `signal_type`:**

- **Single JOIN for the dashboard.** The API endpoint `/{symbol}/{period}` does one `JOIN` between `signals` and `ohlcv` and returns all metrics for the chart. With per-metric tables, that becomes 4+ JOINs or a UNION ALL.
- **Adding a new indicator is zero-schema.** Drop in `rsi.sql` that `INSERT`s rows with `signal_type = 'rsi_14'`. No `ALTER TABLE`, no migration. The dashboard auto-renders it the moment the SQL writes rows.
- **Sparse series are cheap.** A 20-day momentum value is null for the first 20 bars of each ticker. Storing it in a column would either waste space with NULLs in the same column for unrelated series, or require a separate `momentum` table. The discriminator column makes "this ticker doesn't have enough history" a single `WHERE signal_type = '...'` query.
- **The cost is one index hit.** The dashboard filters on `(ticker_id, signal_type, trade_date)`. A composite index handles it.

**Why not JSONB per bar:** the metrics are scalar numbers with a known shape; JSONB is wasted structure and slower to aggregate.

---

## API framework: FastAPI

**Alternatives considered:** Flask, Django REST Framework, Starlette raw, aiohttp.

**Why FastAPI:**

- **Pydantic-validated request/response models for free.** Every query parameter and response body is typed. We don't have to write a separate validation layer.
- **Auto-generated OpenAPI docs at `/docs`.** Useful for testing by hand and for any future client generator.
- **Async-first but sync-friendly.** Our handlers do blocking `pd.read_sql` calls (SQLAlchemy's sync engine is fine for this workload), and FastAPI runs them in a threadpool transparently. No `async def` ceremony required.
- **Tiny surface area.** Five endpoints, one file, zero boilerplate.

**Why not Flask:** no type validation, no auto-docs, and WSGI sync-only is the wrong default for an API that may grow.

**Why not DRF:** the project is a single-file API with five routes. Django's admin/auth/ORM stack is dead weight here.

**Why not Starlette raw:** we'd reinvent Pydantic parsing and OpenAPI generation. FastAPI is built on Starlette, so we get the underlying performance anyway.

---

## Data source: yfinance

**Alternatives considered:** Polygon.io (free tier), Alpha Vantage, Tiingo, paid Polygon.

**Why yfinance for this project:**

- **Zero-friction auth.** No API key to manage, no rate-limit registration. `pip install yfinance` and you're done.
- **Unified daily-bar history.** `yf.download(ticker, period="5y")` returns a clean DataFrame with `Open, High, Low, Close, Volume, Date` for any symbol — leveraged ETFs, equities, indices. This is the exact shape we need.
- **Sufficient for development & backtesting.** Good enough for a personal project; not appropriate for production trading.

**Why not Polygon free tier:** requires a key, has 5-calls/min rate limits (which would make bulk `ingestion.py --ftime` slow), and the aggregates endpoint returns a different shape that needs more transformation code.

**Migration path:** when this becomes a production-ish system, the loader in `ingestion.py` is the only file that needs to change. The `ohlcv` table contract is the abstraction boundary.

---

## Loader architecture: two scripts, one shared module

**Why `ingestion.py` and `extra_ingestion.py` instead of one:**

- **First-time vs incremental have different needs.** First-time ingestion needs 5 years of history and an `ON CONFLICT DO NOTHING` upsert. Daily refresh needs 1 trading day and an `ON CONFLICT DO UPDATE`. Encoding both in one script with flags led to nested conditionals and ambiguous behavior.
- **Cron predictability.** The nightly cron runs `extra_ingestion.py` (small, idempotent, fast). Running `ingestion.py --ftime` accidentally would re-download 5 years and append duplicates.
- **Single source of truth for the schema mapping.** Both scripts use the same `yf.download → reset_index → lowercase columns → to_sql` pipeline. We could DRY this into a third module, but at 30 lines the duplication is cheaper than the indirection.

---

## Frontend: vanilla HTML + Chart.js, no build step

**Alternatives considered:** React, Svelte, Plotly, D3, a Jupyter notebook.

**Why vanilla + Chart.js:**

- **Zero build pipeline.** The user can open `index.html` directly in a browser and it works. No `npm install`, no `webpack`, no transpiler.
- **Chart.js handles the multi-series line + bar layout in ~50 lines.** Plotly and D3 would each require either a heavier bundle or more code for the same result.
- **The UI is a dashboard, not an app.** There's no routing, no state beyond the current ticker, no forms. React's value proposition is wasted here.

**Why not a Jupyter notebook:** notebooks hide the data pipeline behind cells and make it harder to share, demo, or schedule. The dashboard is the deliverable.

**Why not Plotly:** heavier, more opinionated, and the styling/CSS we already wrote wouldn't transfer. Chart.js's CDN drop-in is a one-line integration.

---

## Orchestration: bash + cron

**Alternatives considered:** Airflow, Prefect, Dagster, a Python `while True` loop.

**Why a 16-line bash script + crontab:**

- **The job is "run 4 SQL files in order, log output, exit."** That's exactly what bash is for. Pulling in Airflow to schedule one job is dramatic.
- **Observable failure modes.** The script writes to `logs/pipeline.log` on every step. If a SQL fails, the `exit 1` is captured in the log. A scheduler would add value only when there are dozens of jobs with dependencies — we have four.
- **Portable.** No Python venv activation, no `pip install` of a scheduler, no `docker-compose`. The script is the contract.

**Why not a Python loop:** the heavy lifting is in the SQL files, not Python. Wrapping them in a Python script would just be a slower, more verbose `subprocess.run`.

---

## Summary

| Choice | Why it's right for *this* project |
|---|---|
| PostgreSQL | Local, free, mature window functions, exact numeric types |
| SQL-only metrics | Compute belongs with the data; reusable across cron/api/psql |
| Wide `signals` table | Single JOIN; adding an indicator is zero-schema |
| FastAPI | Typed, auto-documented, minimal boilerplate |
| yfinance | Zero-auth, clean daily-bar output, good enough for backtesting |
| Two scripts (first-time + incremental) | Different semantics, no accidental re-ingestion |
| Vanilla HTML + Chart.js | No build step; dashboard is the deliverable |
| bash + cron | One job, four files, logs and exit codes are enough |
