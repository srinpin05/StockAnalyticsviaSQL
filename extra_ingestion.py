import yfinance as yf
from sqlalchemy import create_engine, text

engine = create_engine("postgresql://localhost/stock_analytics")
TICKERS = ["AAPL", "MSFT", "NVDA", "TSLA", "SPY", "SOXL", "KORU"]

def ingest_daily(symbol: str, preiod: str = '1d'):
    df = yf.download(symbol, period="1d", auto_adjust=True)
    df.columns = df.columns.get_level_values(0)  # keep only the first level (field names)
    df.columns = [c.lower() for c in df.columns]  # lowercase to match your schema
    df = df.reset_index().rename(columns={
        "Date": "trade_date", "Open": "open",
        "High": "high",  "Low": "low",
        "Close": "close", "Volume": "volume"
    })
    with engine.connect() as conn:
        tid = conn.execute(text("SELECT ticker_id FROM tickers WHERE symbol=:s"),{"s": symbol}).scalar()
        conn.commit()
    df["ticker_id"] = tid
    with engine.begin() as conn:
        df[["ticker_id","trade_date","open","high","low","close","volume"]].to_sql("ohlcv", engine, if_exists="append", index=False, method=None)

for t in TICKERS:
    ingest_daily(t)