CREATE TEMP TABLE staging (
    ts DATE, open NUMERIC, high NUMERIC, low NUMERIC,
    close NUMERIC, volume BIGINT, symbol VARCHAR(10)
);
\copy staging FROM '/data/SP500History.csv' DELIMITER ',' CSV HEADER
INSERT INTO Stock (symbol, company_name)
SELECT DISTINCT symbol, symbol FROM staging ON CONFLICT DO NOTHING;
INSERT INTO DailyPrice (symbol, date, open, high, low, close, volume)
SELECT symbol, ts, open, high, low, close, volume FROM staging ON CONFLICT DO NOTHING;
SELECT count(*) AS stocks FROM Stock;
SELECT count(*) AS price_rows, min(date), max(date) FROM DailyPrice;
