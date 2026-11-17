\timing on
\echo '--- Q1: Beta of AAPL vs the market, all 5 years'
SELECT COVAR_POP(r.ret, m.mret) / VAR_POP(m.mret) AS beta
FROM DailyReturn r JOIN MarketReturn m ON m.date = r.date
WHERE r.symbol = 'AAPL' AND r.ret IS NOT NULL;

\echo '--- Q2: Beta of AAPL vs the market, last year only'
SELECT COVAR_POP(r.ret, m.mret) / VAR_POP(m.mret) AS beta
FROM DailyReturn r JOIN MarketReturn m ON m.date = r.date
WHERE r.symbol = 'AAPL' AND r.ret IS NOT NULL AND r.date BETWEEN '2017-02-08' AND '2018-02-07';

\echo '--- Q3: Correlation of AAPL and MSFT daily returns, all 5 years'
SELECT CORR(a.ret, b.ret)
FROM DailyReturn a JOIN DailyReturn b ON a.date = b.date
WHERE a.symbol = 'AAPL' AND b.symbol = 'MSFT' AND a.ret IS NOT NULL AND b.ret IS NOT NULL;

\echo '--- Q4: Coefficient of variation of every stock, last year (top 5 shown)'
SELECT symbol, STDDEV_POP(close) / AVG(close) AS cov
FROM DailyPrice WHERE date BETWEEN '2017-02-08' AND '2018-02-07'
GROUP BY symbol ORDER BY cov DESC LIMIT 5;
