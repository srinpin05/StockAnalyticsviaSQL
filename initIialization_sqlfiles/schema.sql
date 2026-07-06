DROP TABLE IF EXISTS ohlcv;
DROP TABLE IF EXISTS signals;
DROP TABLE IF EXISTS tickers;
CREATE TABLE tickers(
    ticker_id SERIAL PRIMARY KEY,
    symbol TEXT NOT NULL UNIQUE,
    name TEXT
);

CREATE TABLE ohlcv(
    ticker_id INT REFERENCES tickers(ticker_id),
    trade_date DATE NOT NULL, 
    open NUMERIC(12,3),
    close NUMERIC(12,3),
    low NUMERIC(12, 3),
    high NUMERIC(12, 3),
    volume NUMERIC(15, 0)
);


CREATE TABLE signals(
    ticker_id INT REFERENCES tickers(ticker_id),
    trade_date DATE NOT NULL,
    signal_type TEXT, 
    signal_value NUMERIC(12, 3)
);
