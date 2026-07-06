WITH base AS(
    SELECT trade_date, ticker_id, close,
    LN(close / LAG(close) OVER w) AS log_returns
    FROM ohlcv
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
);