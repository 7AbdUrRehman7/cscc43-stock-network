\timing on
\echo '--- Q1: Beta of AAPL vs the market, all 5 years'
WITH r AS (
  SELECT symbol, date, close / LAG(close) OVER (PARTITION BY symbol ORDER BY date) - 1 AS ret
  FROM DailyPrice
), m AS (SELECT date, AVG(ret) AS mret FROM r WHERE ret IS NOT NULL GROUP BY date)
SELECT COVAR_POP(r.ret, m.mret) / VAR_POP(m.mret) AS beta
FROM r JOIN m ON m.date = r.date WHERE r.symbol = 'AAPL' AND r.ret IS NOT NULL;

\echo '--- Q2: Beta of AAPL vs the market, last year only'
WITH r AS (
  SELECT symbol, date, close / LAG(close) OVER (PARTITION BY symbol ORDER BY date) - 1 AS ret
  FROM DailyPrice WHERE date BETWEEN '2017-02-08' AND '2018-02-07'
), m AS (SELECT date, AVG(ret) AS mret FROM r WHERE ret IS NOT NULL GROUP BY date)
SELECT COVAR_POP(r.ret, m.mret) / VAR_POP(m.mret) AS beta
FROM r JOIN m ON m.date = r.date WHERE r.symbol = 'AAPL' AND r.ret IS NOT NULL;

\echo '--- Q3: Correlation of AAPL and MSFT daily returns, all 5 years'
WITH a AS (
  SELECT date, close / LAG(close) OVER (ORDER BY date) - 1 AS ret FROM DailyPrice WHERE symbol = 'AAPL'
), b AS (
  SELECT date, close / LAG(close) OVER (ORDER BY date) - 1 AS ret FROM DailyPrice WHERE symbol = 'MSFT'
)
SELECT CORR(a.ret, b.ret) FROM a JOIN b ON a.date = b.date WHERE a.ret IS NOT NULL AND b.ret IS NOT NULL;

\echo '--- Q4: Coefficient of variation of every stock, last year (top 5 shown)'
SELECT symbol, STDDEV_POP(close) / AVG(close) AS cov
FROM DailyPrice WHERE date BETWEEN '2017-02-08' AND '2018-02-07'
GROUP BY symbol ORDER BY cov DESC LIMIT 5;
