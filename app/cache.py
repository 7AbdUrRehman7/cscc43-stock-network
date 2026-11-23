"""Keeps the saved (cached) statistics up to date (Abd).

DailyReturn and MarketReturn are saved results made from DailyPrice.
After new prices are added, call refresh_returns() so they stay correct.
"""
import psycopg2


def refresh_returns(conn):
    """Rebuild the saved daily returns and market returns. Returns True if done."""
    try:
        with conn, conn.cursor() as cur:
            cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY DailyReturn")
            cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY MarketReturn")
            # old saved statistics are no longer correct once a price is added
            cur.execute("DELETE FROM StockPairStatCache")
            cur.execute("DELETE FROM StockStatCache")
        return True
    except psycopg2.errors.UndefinedTable:
        conn.rollback()  # the speed-up (db/speedup.sql) has not been installed
        return False
