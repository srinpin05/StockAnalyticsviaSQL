
INSERT INTO signals (ticker_id, trade_date, signal_type, signal_value)
SELECT ticker_id, trade_date, 'vwap', SUM(volume*close) OVER w / NULLIF(SUM(volume) OVER w, 0) as vwap
FROM ohlcv
WINDOW w AS
    (
        PARTITION BY ticker_id
        ORDER BY trade_date
        ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
    )