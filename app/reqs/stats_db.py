import math
import pandas as pd


# TODO: Delete this after running
def ensure_cache_tables(conn):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS StockStatCache (
                symbol      VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
                start_date  DATE NOT NULL,
                end_date    DATE NOT NULL,
                cov         DOUBLE PRECISION,
                beta        DOUBLE PRECISION,
                sample_days INT NOT NULL,
                computed_at TIMESTAMP NOT NULL DEFAULT now(),
                PRIMARY KEY (symbol, start_date, end_date)
            );

            CREATE TABLE IF NOT EXISTS StockPairStatCache (
                symbol_a    VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
                symbol_b    VARCHAR(20) NOT NULL REFERENCES Stock(symbol) ON DELETE CASCADE,
                start_date  DATE NOT NULL,
                end_date    DATE NOT NULL,
                covariance  DOUBLE PRECISION,
                correlation DOUBLE PRECISION,
                sample_days INT NOT NULL,
                computed_at TIMESTAMP NOT NULL DEFAULT now(),
                PRIMARY KEY (symbol_a, symbol_b, start_date, end_date),
                CHECK (symbol_a <= symbol_b)
            );
            """
        )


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


def _clean_float(val):
    """Convert NaN/inf/numpy scalars into Python float or None for PostgreSQL."""
    if val is None or pd.isna(val):
        return None
    fval = float(val)
    return fval if math.isfinite(fval) else None


def _load_price_df(conn, start_date, end_date, symbols=None):
    """Fetch DailyPrice rows and pivot into a sorted (date x symbol) float DataFrame."""
    with conn, conn.cursor() as cur:
        if symbols is not None:
            cur.execute(
                """
                SELECT date, symbol, close
                FROM DailyPrice
                WHERE symbol = ANY(%s)
                  AND date BETWEEN %s AND %s
                """,
                (symbols, start_date, end_date),
            )
        else:
            cur.execute(
                """
                SELECT date, symbol, close
                FROM DailyPrice
                WHERE date BETWEEN %s AND %s
                """,
                (start_date, end_date),
            )
        rows = cur.fetchall()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=["date", "symbol", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df.pivot(index="date", columns="symbol", values="close").sort_index()


def _compute_and_cache_single_stats(conn, missing_symbols, start_date, end_date):
    """Compute COV and Beta and store in StockStatCache."""
    if not missing_symbols:
        return

    prices_df = _load_price_df(conn, start_date, end_date)
    if prices_df.empty:
        rows_to_insert = [(sym, start_date, end_date, None, None, 0) for sym in missing_symbols]
    else:
        sub_prices = prices_df.reindex(columns=missing_symbols)
        cov_series = sub_prices.std() / sub_prices.mean()
        days_series = sub_prices.count()

        rets = prices_df.pct_change(fill_method=None).dropna(how="all")
        mkt = rets.mean(axis=1)
        mkt_var = _clean_float(mkt.var())

        if mkt_var and mkt_var > 0:
            sub_rets = rets.reindex(columns=missing_symbols)
            betas = sub_rets.apply(lambda col: col.cov(mkt)) / mkt_var
        else:
            betas = pd.Series(dtype=float)

        rows_to_insert = [
            (
                sym,
                start_date,
                end_date,
                _clean_float(cov_series.get(sym)),
                _clean_float(betas.get(sym)),
                int(days_series.get(sym, 0)),
            )
            for sym in missing_symbols
        ]

    with conn, conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO StockStatCache (symbol, start_date, end_date, cov, beta, sample_days, computed_at)
            VALUES (%s, %s, %s, %s, %s, %s, now())
            ON CONFLICT (symbol, start_date, end_date)
            DO UPDATE SET cov = EXCLUDED.cov,
                          beta = EXCLUDED.beta,
                          sample_days = EXCLUDED.sample_days,
                          computed_at = now()
            """,
            rows_to_insert,
        )


def _compute_and_cache_pair_stats(conn, missing_pairs, start_date, end_date):
    """Compute pairwise covariance and correlation matrices and cache."""
    if not missing_pairs:
        return

    involved_symbols = sorted({s for pair in missing_pairs for s in pair})
    prices_df = _load_price_df(conn, start_date, end_date, symbols=involved_symbols)

    if prices_df.empty:
        rows_to_insert = [
            (sym_a, sym_b, start_date, end_date, None, None, 0)
            for sym_a, sym_b in missing_pairs
        ]
    else:
        rets = prices_df.reindex(columns=involved_symbols).pct_change(fill_method=None)
        cov_matrix = rets.cov()
        corr_matrix = rets.corr()

        rows_to_insert = []
        for sym_a, sym_b in missing_pairs:
            if sym_a == sym_b:
                overlap_days = int(rets[sym_a].notna().sum())
            else:
                overlap_days = int((rets[sym_a].notna() & rets[sym_b].notna()).sum())

            rows_to_insert.append(
                (
                    sym_a,
                    sym_b,
                    start_date,
                    end_date,
                    _clean_float(cov_matrix.loc[sym_a, sym_b]),
                    _clean_float(corr_matrix.loc[sym_a, sym_b]),
                    overlap_days,
                )
            )

    with conn, conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO StockPairStatCache (
                symbol_a, symbol_b, start_date, end_date, covariance, correlation, sample_days, computed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, now())
            ON CONFLICT (symbol_a, symbol_b, start_date, end_date)
            DO UPDATE SET covariance = EXCLUDED.covariance,
                          correlation = EXCLUDED.correlation,
                          sample_days = EXCLUDED.sample_days,
                          computed_at = now()
            """,
            rows_to_insert,
        )


def get_collection_statistics(conn, symbols, start_date, end_date):
    """
    Fetch (and compute/cache if missing) COV, Beta, Covariance, and Correlation
    for a sorted list of unique symbols over [start_date, end_date].

    Returns (single_stats, pair_stats):
      - single_stats: dict[symbol -> (cov, beta, sample_days)]
      - pair_stats:   dict[(sym_a, sym_b) -> (covariance, correlation, sample_days)] with sym_a <= sym_b
    """
    ensure_cache_tables(conn)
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