from collections import defaultdict
from decimal import Decimal

def _exists(conn, sql, params):
    with conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone() is not None


def get_list_header(conn, list_id, user_id):
    """Return (name, is_public, owner_id, owner_name) if accessible, else None."""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.name, sl.is_public, sl.user_id, a.username
            FROM StockList sl
            JOIN Account a ON a.user_id = sl.user_id
            WHERE sl.list_id = %s
              AND (
                  sl.user_id = %s
                  OR sl.is_public = TRUE
                  OR EXISTS (
                      SELECT 1
                      FROM SharedWith sw
                      JOIN Friends f ON f.user_id1 = LEAST(sl.user_id, %s)
                                    AND f.user_id2 = GREATEST(sl.user_id, %s)
                      WHERE sw.list_id = sl.list_id
                        AND sw.user_id = %s
                  )
              )
            """,
            (list_id, user_id, user_id, user_id, user_id),
        )
        return cur.fetchone()


def _compute_list_values(cur, list_ids):
    """Return dict[list_id -> Decimal total value] (total value of a stock holding in a list) using latest close prices."""
    if not list_ids:
        return {}

    cur.execute(
        """
        SELECT DISTINCT ON (d.symbol) d.symbol, d.close
        FROM DailyPrice d
        JOIN Contains c ON c.symbol = d.symbol
        WHERE c.list_id = ANY(%s)
        ORDER BY d.symbol, d.date DESC
        """,
        (list_ids,),
    )
    latest_prices = dict(cur.fetchall())

    cur.execute(
        """
        SELECT list_id, symbol, shares
        FROM Contains
        WHERE list_id = ANY(%s)
        """,
        (list_ids,),
    )
    values = defaultdict(Decimal)
    for lid, symbol, shares in cur.fetchall():
        price = latest_prices.get(symbol)
        if price is not None:
            values[lid] += shares * price

    return values


def get_my_lists(conn, user_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT list_id, name, is_public
            FROM StockList
            WHERE user_id = %s
            ORDER BY list_id
            """,
            (user_id,),
        )
        lists = cur.fetchall()
        if not lists:
            return []

        list_ids = [row[0] for row in lists]

        cur.execute(
            """
            SELECT sw.list_id, COUNT(*)
            FROM SharedWith sw
            JOIN Friends f
              ON f.user_id1 = LEAST(%s, sw.user_id)
             AND f.user_id2 = GREATEST(%s, sw.user_id)
            WHERE sw.list_id = ANY(%s)
            GROUP BY sw.list_id
            """,
            (user_id, user_id, list_ids),
        )
        shared_counts = dict(cur.fetchall())
        values = _compute_list_values(cur, list_ids)

    return [
        (lid, name, is_public, shared_counts.get(lid, 0), values.get(lid, Decimal(0)))
        for lid, name, is_public in lists
    ]


def get_shared_lists(conn, user_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id, sl.name, a.username
            FROM StockList sl
            JOIN SharedWith sw ON sw.list_id = sl.list_id
            JOIN Account a     ON a.user_id = sl.user_id
            JOIN Friends f     ON f.user_id1 = LEAST(sl.user_id, %s)
                              AND f.user_id2 = GREATEST(sl.user_id, %s)
            WHERE sw.user_id = %s
              AND sl.is_public = FALSE
            ORDER BY sl.list_id
            """,
            (user_id, user_id, user_id),
        )
        lists = cur.fetchall()
        if not lists:
            return []

        values = _compute_list_values(cur, [row[0] for row in lists])

    return [
        (lid, name, username, values.get(lid, Decimal(0)))
        for lid, name, username in lists
    ]


def get_public_lists(conn):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id, sl.name, a.username
            FROM StockList sl
            JOIN Account a ON a.user_id = sl.user_id
            WHERE sl.is_public = TRUE
            ORDER BY sl.list_id
            """
        )
        lists = cur.fetchall()
        if not lists:
            return []

        values = _compute_list_values(cur, [row[0] for row in lists])

    return [
        (lid, name, username, values.get(lid, Decimal(0)))
        for lid, name, username in lists
    ]


def get_shared_friends(conn, list_id, owner_id):
    """Get friends that this list is shared with"""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT a.user_id, a.username
            FROM SharedWith sw
            JOIN Account a ON a.user_id = sw.user_id
            JOIN Friends f ON f.user_id1 = LEAST(%s, sw.user_id)
                          AND f.user_id2 = GREATEST(%s, sw.user_id)
            WHERE sw.list_id = %s
            ORDER BY a.username
            """,
            (owner_id, owner_id, list_id),
        )
        return cur.fetchall()


def get_list_holdings(conn, list_id):
    """Fetch stocks in the list and their latest closing price."""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.symbol, c.shares, lp.close, c.shares * lp.close
            FROM Contains c
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = c.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE c.list_id = %s
            ORDER BY c.symbol
            """,
            (list_id,),
        )
        return cur.fetchall()


def list_name_exists(conn, user_id, name):
    """Check if the user aleady has a list with this name"""
    return _exists(
        conn,
        "SELECT 1 FROM StockList WHERE user_id = %s AND name = %s",
        (user_id, name),
    )


def create_list(conn, name, is_public, user_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO StockList (name, is_public, user_id) VALUES (%s, %s, %s) RETURNING list_id",
            (name, is_public, user_id),
        )
        return cur.fetchone()[0]


def stock_exists(conn, symbol):
    return _exists(conn, "SELECT 1 FROM Stock WHERE symbol = %s", (symbol,))


def update_list_stock(conn, list_id, symbol, shares):
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO Contains (list_id, symbol, shares) VALUES (%s, %s, %s) "
            "ON CONFLICT (list_id, symbol) DO UPDATE SET shares = EXCLUDED.shares",
            (list_id, symbol, shares),
        )


def delete_list_stock(conn, list_id, symbol):
    return _exists(
        conn,
        "DELETE FROM Contains WHERE list_id = %s AND symbol = %s RETURNING 1",
        (list_id, symbol),
    )


def get_list_symbols(conn, list_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT symbol FROM Contains WHERE list_id = %s ORDER BY symbol",
            (list_id,),
        )
        return [r[0] for r in cur.fetchall()]


def set_list_visibility(conn, list_id, owner_id, is_public):
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE StockList SET is_public = %s WHERE list_id = %s AND user_id = %s",
            (is_public, list_id, owner_id),
        )
        if not is_public:
            cur.execute("DELETE FROM SharedWith WHERE list_id = %s", (list_id,))


def get_share_candidates(conn, list_id, owner_id):
    """Get friends which you can share your list with"""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT a.user_id, a.username
            FROM Friends f
            JOIN Account a ON a.user_id = CASE WHEN f.user_id1 = %s THEN f.user_id2
                                               ELSE f.user_id1 END
            WHERE (f.user_id1 = %s OR f.user_id2 = %s)
              AND NOT EXISTS (
                  SELECT 1 FROM SharedWith sw
                  WHERE sw.list_id = %s AND sw.user_id = a.user_id
              )
            ORDER BY a.username
            """,
            (owner_id, owner_id, owner_id, list_id),
        )
        return cur.fetchall()


def share_list_with_friend(conn, list_id, owner_id, friend_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE StockList SET is_public = FALSE WHERE list_id = %s AND user_id = %s AND is_public = TRUE",
            (list_id, owner_id),
        )
        cur.execute(
            "INSERT INTO SharedWith (list_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (list_id, friend_id),
        )


def unshare_list_with_friend(conn, list_id, friend_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM SharedWith WHERE list_id = %s AND user_id = %s",
            (list_id, friend_id),
        )


def delete_user_list(conn, list_id, owner_id):
    """Delete list owned by owner_id and return its name, or None if not found."""
    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM StockList WHERE list_id = %s AND user_id = %s RETURNING name",
            (list_id, owner_id),
        )
        row = cur.fetchone()
        return row[0] if row else None