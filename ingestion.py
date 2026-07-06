import yfinance as yf
from sqlalchemy import create_engine, text
import argparse
engine = create_engine("postgresql://localhost/stock_analytics")
TICKERS = ["AAPL", "MSFT", "NVDA", "TSLA", "SPY", "SOXL", "KORU"]

def ingest_ticker(symbol: str, period: str = "5y"):
    df = yf.download(symbol, period=period, auto_adjust=True)
    df.columns = df.columns.get_level_values(0)  # keep only the first level (field names)
    df.columns = [c.lower() for c in df.columns]  # lowercase to match your schema
    df = df.reset_index().rename(columns={
        "Date": "trade_date", "Open": "open",
        "High": "high",  "Low": "low",
        "Close": "close", "Volume": "volume"
    })
    with engine.connect() as conn:
        conn.execute(text("INSERT INTO tickers(symbol) VALUES (:s) ON CONFLICT (symbol) DO NOTHING"), {"s": symbol})
        tid = conn.execute(text("SELECT ticker_id FROM tickers WHERE symbol=:s"),{"s": symbol}).scalar()
        conn.commit()
    df["ticker_id"] = tid
    df[["ticker_id","trade_date","open","high","low","close","volume"]].to_sql("ohlcv", engine, if_exists="append", index=False, method=None)

def add_analytics(symbol: str):
    #Obtain ticker_id
    with engine.connect() as conn:
        tid = conn.execute(text("SELECT ticker_id FROM tickers WHERE symbol=:s"),{"s": symbol}).scalar()
        conn.commit()

    #Perform vwap
    with engine.connect() as conn:
        conn.execute(text("""
        
        INSERT INTO signals (ticker_id, trade_date, signal_type, signal_value)
        SELECT ticker_id, trade_date, 'vwap', SUM(volume*close) OVER w / NULLIF(SUM(volume) OVER w, 0) as vwap
        FROM ohlcv
        WHERE ticker_id = :t
        WINDOW w AS
        (
        PARTITION BY ticker_id
        ORDER BY trade_date
        ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
        )  
        """), {"t": tid})
        conn.commit()
        
    #Perform rolling_volatility
    with engine.connect() as conn:
        conn.execute(text("""
        
        WITH base AS(
            SELECT trade_date, ticker_id, close,
            LN(close / LAG(close) OVER w) AS log_returns
            FROM ohlcv
            WHERE ticker_id = :t
            WINDOW w AS(
                PARTITION BY ticker_id
                ORDER BY trade_date ASC
            )
        )
        INSERT INTO signals (trade_date, ticker_id, signal_type, signal_value)
        SELECT trade_date, ticker_id, 'rolling_vol', 
            SQRT(252)*STDDEV(log_returns) OVER l AS roll_val_ann
        FROM base
        WINDOW l AS(
            PARTITION BY ticker_id
            ORDER BY trade_date ASC
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
        )
        """), {"t": tid})
        conn.commit()

    #Perform momentum
    with engine.connect() as conn:
        conn.execute(text("""
        
        WITH base AS(
            SELECT 
                ticker_id, 
                trade_date, 
                close,
                ((close - LAG(close, 20) OVER w) / LAG(close, 20) OVER w)*100 AS momentum_20d
            FROM ohlcv
            WINDOW w AS 
            (
                PARTITION BY ticker_id
                ORDER BY trade_date ASC
                ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
            )
        )
        INSERT INTO signals(ticker_id, trade_date, signal_type, signal_value)
        SELECT
            ticker_id, 
            trade_date,
            'momentum_rank',
            RANK() OVER l AS momentum_ranking
        FROM base
        WINDOW l AS(
            PARTITION BY trade_date
            ORDER BY momentum_20d DESC
        )
        UNION ALL 
        SELECT
            ticker_id, 
            trade_date,
            '20d_momentum',
            momentum_20d
        FROM base
        WINDOW l AS(
            PARTITION BY trade_date
            ORDER BY momentum_20d DESC
        )
        """), {"t": tid})
        conn.commit()

    #Perform bollinger
    with engine.connect() as conn:
        conn.execute(text("""
        
        INSERT INTO signals (ticker_id, trade_date, signal_type, signal_value)
        SELECT ticker_id, trade_date, 
            'sma_20',
            AVG(close) OVER w AS sma_20
        FROM ohlcv
        WHERE ticker_id = :t
        WINDOW w AS (
            PARTITION BY ticker_id
            ORDER BY trade_date ASC
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
            )

        UNION ALL

        SELECT ticker_id, trade_date, 'bollinger_up',
            AVG(close) OVER w + 2 * STDDEV(close) OVER w AS bol_up
        FROM ohlcv
        WHERE ticker_id = :t
        WINDOW w AS (
            PARTITION BY ticker_id
            ORDER BY trade_date ASC
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
            )

        UNION ALL
        
        SELECT ticker_id, trade_date,
            'bollinger_down',
            AVG(close) OVER w - 2 * STDDEV(close) OVER w as bol_down

        FROM ohlcv
        WHERE ticker_id = :t
        WINDOW w AS (
            PARTITION BY ticker_id
            ORDER BY trade_date ASC
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
            );

        """), {"t": tid})
        conn.commit()
def remove_ticker(symbol: str):
    with engine.connect() as conn:
        tid = conn.execute(text("SELECT ticker_id FROM tickers WHERE symbol=:s"),{"s": symbol}).scalar()
        conn.commit()
    
    #DELETE ticker data from all tables once ticker_id is obtained.
    with engine.connect() as conn:
        conn.execute(text("""
        DELETE FROM ohlcv WHERE ticker_id = :t
        """), {"t": tid})
        conn.commit()
    with engine.connect() as conn:
        conn.execute(text("""
        DELETE FROM signals WHERE ticker_id = :t
        """), {"t": tid})
        conn.commit()
    with engine.connect() as conn:
        conn.execute(text("""
        DELETE FROM tickers WHERE ticker_id = :t
        """), {"t": tid})
        conn.commit()
def main():
    parser = argparse.ArgumentParser(description="Stock Analytics")
    parser.add_argument("--symbol", type=str)
    parser.add_argument("--add", action="store_true")
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--ftime", action="store_true", help="boolean flag to determine whether it is the first time this script is being called or not (initialization vs adding)")

    args = parser.parse_args()
    
    if args.ftime:
        for t in TICKERS:
            ingest_ticker(t)
        return
    if args.add:
        ingest_ticker(args.symbol)
        add_analytics(args.symbol)
    if args.remove:
        remove_ticker(args.symbol)


    print(args.symbol)


if __name__ == "__main__":
    main()



