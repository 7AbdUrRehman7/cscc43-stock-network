def get_date_bounds(conn):
    """Return (min_date, max_date) available in DailyPrice, or (None, None)."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT MIN(date), MAX(date) FROM DailyPrice")
        return cur.fetchone()


def filter_existing_symbols(conn, symbols):
    """Return subset of symbols that exist in Stock, preserving sorted order."""
    if not symbols:
        return []
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT symbol FROM Stock WHERE symbol = ANY(%s) ORDER BY symbol",
            (list(set(symbols)),),
        )
        return [r[0] for r in cur.fetchall()]


# The statistics are worked out inside the database (SQL), not in Python.
# They read the saved tables DailyReturn and MarketReturn (db/speedup.sql),
# which hold each stock's daily return and the market's average daily return.


def _compute_and_cache_single_stats(conn, missing_symbols, start_date, end_date):
    """Work out COV and Beta in SQL and store them in StockStatCache."""
    if not missing_symbols:
        return

    with conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO StockStatCache (symbol, start_date, end_date, cov, beta, sample_days, computed_at)
            SELECT s.symbol, %(start)s, %(end)s, c.cov, b.beta, COALESCE(c.days, 0), now()
            FROM unnest(%(symbols)s::text[]) AS s(symbol)
            LEFT JOIN (
                -- COV = standard deviation of the close price / average close price
                SELECT symbol,
                       STDDEV_SAMP(close) / NULLIF(AVG(close), 0) AS cov,
                       COUNT(*) AS days
                FROM DailyPrice
                WHERE symbol = ANY(%(symbols)s) AND date BETWEEN %(start)s AND %(end)s
                GROUP BY symbol
            ) c ON c.symbol = s.symbol
            LEFT JOIN (
                -- Beta = covariance(stock return, market return) / variance(market return)
                SELECT r.symbol,
                       COVAR_SAMP(r.ret, m.mret)
                         / NULLIF((SELECT VAR_SAMP(mret) FROM MarketReturn
                                   WHERE date BETWEEN %(start)s AND %(end)s), 0) AS beta
                FROM DailyReturn r
                JOIN MarketReturn m ON m.date = r.date
                WHERE r.symbol = ANY(%(symbols)s)
                  AND r.date BETWEEN %(start)s AND %(end)s
                  AND r.ret IS NOT NULL
                GROUP BY r.symbol
            ) b ON b.symbol = s.symbol
            ON CONFLICT (symbol, start_date, end_date)
            DO UPDATE SET cov = EXCLUDED.cov,
                          beta = EXCLUDED.beta,
                          sample_days = EXCLUDED.sample_days,
                          computed_at = now()
            """,
            {"symbols": list(missing_symbols), "start": start_date, "end": end_date},
        )


def _compute_and_cache_pair_stats(conn, missing_pairs, start_date, end_date):
    """Work out covariance and correlation of daily returns in SQL and store them."""
    if not missing_pairs:
        return

    involved_symbols = sorted({s for pair in missing_pairs for s in pair})

    with conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO StockPairStatCache (
                symbol_a, symbol_b, start_date, end_date, covariance, correlation, sample_days, computed_at
            )
            SELECT a.symbol, b.symbol, %(start)s, %(end)s, p.covariance, p.correlation, COALESCE(p.days, 0), now()
            FROM unnest(%(symbols)s::text[]) AS a(symbol)
            JOIN unnest(%(symbols)s::text[]) AS b(symbol)
              ON a.symbol COLLATE "C" <= b.symbol COLLATE "C"
            LEFT JOIN (
                SELECT x.symbol AS sym_a, y.symbol AS sym_b,
                       COVAR_SAMP(x.ret, y.ret) AS covariance,
                       CORR(x.ret, y.ret) AS correlation,
                       COUNT(*) AS days
                FROM DailyReturn x
                JOIN DailyReturn y
                  ON y.date = x.date AND x.symbol COLLATE "C" <= y.symbol COLLATE "C"
                WHERE x.symbol = ANY(%(symbols)s) AND y.symbol = ANY(%(symbols)s)
                  AND x.date BETWEEN %(start)s AND %(end)s
                  AND x.ret IS NOT NULL AND y.ret IS NOT NULL
                GROUP BY x.symbol, y.symbol
            ) p ON p.sym_a = a.symbol AND p.sym_b = b.symbol
            ON CONFLICT (symbol_a, symbol_b, start_date, end_date)
            DO UPDATE SET covariance = EXCLUDED.covariance,
                          correlation = EXCLUDED.correlation,
                          sample_days = EXCLUDED.sample_days,
                          computed_at = now()
            """,
            {"symbols": involved_symbols, "start": start_date, "end": end_date},
        )


def get_collection_statistics(conn, symbols, start_date, end_date):
    """
    Fetch COV, Beta, Covariance, and Correlation for each stock in symbols over the given date
    Cache result if missing
    """
    clean_symbols = sorted(set(symbols))
    if not clean_symbols:
        return {}, {}

    all_pairs = [
        (clean_symbols[i], clean_symbols[j])
        for i in range(len(clean_symbols))
        for j in range(i, len(clean_symbols))
    ]

    single_stats = {}
    pair_stats = {}

    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT symbol, cov, beta, sample_days
            FROM StockStatCache
            WHERE symbol = ANY(%s)
              AND start_date = %s
              AND end_date = %s
            """,
            (clean_symbols, start_date, end_date),
        )
        for sym, cov, beta, days in cur.fetchall():
            single_stats[sym] = (cov, beta, days)

        cur.execute(
            """
            SELECT symbol_a, symbol_b, covariance, correlation, sample_days
            FROM StockPairStatCache
            WHERE symbol_a = ANY(%s)
              AND symbol_b = ANY(%s)
              AND start_date = %s
              AND end_date = %s
            """,
            (clean_symbols, clean_symbols, start_date, end_date),
        )
        for sym_a, sym_b, covar, corr, days in cur.fetchall():
            if (sym_a, sym_b) in all_pairs:
                pair_stats[(sym_a, sym_b)] = (covar, corr, days)

    missing_symbols = [s for s in clean_symbols if s not in single_stats]
    missing_pairs = [p for p in all_pairs if p not in pair_stats]

    if missing_symbols:
        _compute_and_cache_single_stats(conn, missing_symbols, start_date, end_date)
    if missing_pairs:
        _compute_and_cache_pair_stats(conn, missing_pairs, start_date, end_date)

    if missing_symbols or missing_pairs:
        with conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT symbol, cov, beta, sample_days
                FROM StockStatCache
                WHERE symbol = ANY(%s)
                  AND start_date = %s
                  AND end_date = %s
                """,
                (clean_symbols, start_date, end_date),
            )
            single_stats = {
                sym: (cov, beta, days) for sym, cov, beta, days in cur.fetchall()
            }

            cur.execute(
                """
                SELECT symbol_a, symbol_b, covariance, correlation, sample_days
                FROM StockPairStatCache
                WHERE symbol_a = ANY(%s)
                  AND symbol_b = ANY(%s)
                  AND start_date = %s
                  AND end_date = %s
                """,
                (clean_symbols, clean_symbols, start_date, end_date),
            )
            pair_stats = {
                (sym_a, sym_b): (covar, corr, days)
                for sym_a, sym_b, covar, corr, days in cur.fetchall()
                if (sym_a, sym_b) in all_pairs
            }

    return single_stats, pair_stats