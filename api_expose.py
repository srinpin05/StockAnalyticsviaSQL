from fastapi import FastAPI
from sqlalchemy import create_engine, text
import pandas as pd
import ingestion
import datetime
engine = create_engine("postgresql://localhost/stock_analytics")
app = FastAPI()
# AI VibeCode START
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
#AI Vibe Code STOP
@app.get("/watchlist")
def get_watchlist():
    df = pd.read_sql(text("""
        SELECT ticker_id, symbol FROM tickers
    """), engine)
    return df.to_dict(orient="records")


@app.get("/add/{symbol}")
def add_data(symbol: str):
    ingestion.ingest_ticker(symbol)
    ingestion.add_analytics(symbol)



@app.get("/remove/{symbol}")
def remove_data(symbol: str):
    ingestion.remove_ticker(symbol)



@app.get("/{ticker_id}/{metric}/{date}")
def get_metric(ticker_id: int, metric: str, date: str):
    df = pd.read_sql(text("SELECT signal_value FROM signals WHERE signal_type=:m AND ticker_id=:t AND trade_date=:n"), engine, params={"m": metric, "t": ticker_id, "n": date})
    return df.to_dict(orient="records")



@app.get("/{symbol}/{period}")
def get_data(symbol: str, period: int):
    with engine.connect() as conn:
        tid = conn.execute(text("SELECT ticker_id FROM tickers WHERE symbol=:s"), {"s": symbol}).scalar()
        conn.commit()
    df = pd.read_sql(text("""
        SELECT s.ticker_id, s.trade_date, s.signal_type, s.signal_value, o.close, o.open, o.high, o.low, o.volume
        FROM signals s
        JOIN ohlcv o ON s.ticker_id = o.ticker_id AND s.trade_date = o.trade_date
        WHERE s.ticker_id=:t AND s.trade_date >= CURRENT_DATE - (:p * INTERVAL '1 day')
    """), engine, params={"t":tid, "p":period})
    return df.to_dict(orient="records")
