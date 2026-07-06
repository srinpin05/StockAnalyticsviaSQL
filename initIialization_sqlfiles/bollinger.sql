INSERT INTO signals (ticker_id, trade_date, signal_type, signal_value)
SELECT ticker_id, trade_date, 
    'sma_20',
    AVG(close) OVER w AS sma_20
FROM ohlcv

WINDOW w AS (
    PARTITION BY ticker_id
    ORDER BY trade_date ASC
    ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
    )

UNION ALL

SELECT ticker_id, trade_date, 'bollinger_up',
    AVG(close) OVER w + 2 * STDDEV(close) OVER w AS bol_up
FROM ohlcv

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

WINDOW w AS (
    PARTITION BY ticker_id
    ORDER BY trade_date ASC
    ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
    );
