import pandas as pd


def get_recent_closes(conn, symbol, limit=253):
    """
    Fetch up to the most recent limit daily closing prices for symbol
    """
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT date, close
            FROM DailyPrice
            WHERE symbol = %s
            ORDER BY date DESC
            LIMIT %s
            """,
            (symbol, limit),
        )
        rows = cur.fetchall()

    if not rows:
        return pd.DataFrame(columns=["date", "close"])

    df = pd.DataFrame(rows, columns=["date", "close"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)
    return df