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