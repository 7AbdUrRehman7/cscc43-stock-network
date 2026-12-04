import pandas as pd


def get_date_bounds(conn, symbol):
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT MIN(date), MAX(date) FROM DailyPrice WHERE symbol = %s",
            (symbol,),
        )
        return cur.fetchone()


def get_closes_up_to(conn, symbol, cutoff_date, limit=253):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT date, close
            FROM DailyPrice
            WHERE symbol = %s AND date <= %s
            ORDER BY date DESC
            LIMIT %s
            """,
            (symbol, cutoff_date, limit),
        )
        rows = cur.fetchall()

    if not rows:
        return pd.DataFrame(columns=["date", "close"])

    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)
    return df


def get_closes_between(conn, symbol, start_date, end_date):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT date, close
            FROM DailyPrice
            WHERE symbol = %s AND date BETWEEN %s AND %s
            ORDER BY date ASC
            """,
            (symbol, start_date, end_date),
        )
        rows = cur.fetchall()

    if not rows:
        return pd.DataFrame(columns=["date", "close"])

    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"]).reset_index(drop=True)
    return df