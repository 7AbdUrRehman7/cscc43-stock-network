-- Speed-up 1: index for date-range queries across all stocks
CREATE INDEX IF NOT EXISTS idx_dailyprice_date ON DailyPrice (date);

-- Speed-up 2: saved (cached) daily returns, so they are not recalculated every time
CREATE MATERIALIZED VIEW IF NOT EXISTS DailyReturn AS
SELECT symbol, date,
       close / LAG(close) OVER (PARTITION BY symbol ORDER BY date) - 1 AS ret
FROM DailyPrice;
CREATE UNIQUE INDEX IF NOT EXISTS idx_dailyreturn_symbol_date ON DailyReturn (symbol, date);
CREATE INDEX IF NOT EXISTS idx_dailyreturn_date ON DailyReturn (date);

-- Speed-up 3: saved market return per day (average of all stocks)
CREATE MATERIALIZED VIEW IF NOT EXISTS MarketReturn AS
SELECT date, AVG(ret) AS mret FROM DailyReturn WHERE ret IS NOT NULL GROUP BY date;
CREATE UNIQUE INDEX IF NOT EXISTS idx_marketreturn_date ON MarketReturn (date);

ANALYZE;
