"""Demo data: a few users, portfolios, friends and friend requests.

Run once on a loaded database:  .venv/bin/python db/demo_data.py
Safe to run again: users that already exist are skipped.
All demo users have the password demo123.
"""
import os
import sys
from decimal import Decimal

import bcrypt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
from reqs.db import get_conn  # noqa: E402

PASSWORD = "demo123"
MONEY = Decimal("0.01")

# username -> [(portfolio name, cash to deposit, [(symbol, shares), ...]), ...]
USERS = {
    "alice": [
        ("Tech growth", 50000, [("AAPL", 20), ("MSFT", 15), ("GOOGL", 5)]),
        ("Safe savings", 20000, [("KO", 30), ("JNJ", 10)]),
    ],
    "bob": [("Bob's mix", 30000, [("AAPL", 10), ("JPM", 20), ("XOM", 25)])],
    "carol": [("First portfolio", 10000, [("MSFT", 10)])],
    "dave": [("Dave's cash", 5000, [])],
}
FRIENDS = [("alice", "bob"), ("alice", "carol")]
PENDING = [("dave", "alice"), ("bob", "carol")]  # (sender, receiver)


def find_user(cur, name):
    cur.execute("SELECT user_id FROM Account WHERE username = %s", (name,))
    row = cur.fetchone()
    return row[0] if row else None


def create_user(cur, name):
    hashed = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt()).decode()
    cur.execute(
        "INSERT INTO Account (username, email, password) VALUES (%s, %s, %s) RETURNING user_id",
        (name, f"{name}@demo.com", hashed),
    )
    return cur.fetchone()[0]


def create_portfolio(cur, uid, name, cash, holdings):
    cur.execute(
        "INSERT INTO Portfolio (name, cash_balance, user_id) VALUES (%s, %s, %s) RETURNING portfolio_id",
        (name, cash, uid),
    )
    pid = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO Transaction (type, amount, portfolio_id) VALUES ('deposit', %s, %s)",
        (cash, pid),
    )
    for symbol, shares in holdings:
        cur.execute(
            "SELECT close FROM DailyPrice WHERE symbol = %s ORDER BY date DESC LIMIT 1",
            (symbol,),
        )
        row = cur.fetchone()
        if row is None:
            print(f"  skipped {symbol}: no price data")
            continue
        cost = (row[0] * shares).quantize(MONEY)
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance - %s "
            "WHERE portfolio_id = %s AND cash_balance >= %s RETURNING cash_balance",
            (cost, pid, cost),
        )
        if cur.fetchone() is None:
            print(f"  skipped {symbol}: not enough cash")
            continue
        cur.execute(
            "INSERT INTO Holds (portfolio_id, symbol, shares) VALUES (%s, %s, %s) "
            "ON CONFLICT (portfolio_id, symbol) DO UPDATE SET shares = Holds.shares + EXCLUDED.shares",
            (pid, symbol, shares),
        )
        cur.execute(
            "INSERT INTO Transaction (type, amount, shares, portfolio_id, symbol) "
            "VALUES ('buy', %s, %s, %s, %s)",
            (cost, shares, pid, symbol),
        )
    return pid


def main():
    conn = get_conn()
    with conn, conn.cursor() as cur:
        ids = {}
        for name, portfolios in USERS.items():
            uid = find_user(cur, name)
            if uid is not None:
                print(f"{name}: already exists, skipped")
                ids[name] = uid
                continue
            uid = create_user(cur, name)
            ids[name] = uid
            print(f"{name}: created")
            for pname, cash, holdings in portfolios:
                create_portfolio(cur, uid, pname, cash, holdings)
                print(f"  portfolio '{pname}' with {len(holdings)} stocks")

        for a, b in FRIENDS:
            x, y = sorted((ids[a], ids[b]))
            cur.execute(
                "INSERT INTO Friends (user_id1, user_id2) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (x, y),
            )
            cur.execute(
                "INSERT INTO FriendRequest (sender_id, receiver_id, status) "
                "VALUES (%s, %s, 'accepted') ON CONFLICT DO NOTHING",
                (ids[a], ids[b]),
            )
        for sender, receiver in PENDING:
            cur.execute(
                "INSERT INTO FriendRequest (sender_id, receiver_id, status) "
                "VALUES (%s, %s, 'pending') ON CONFLICT DO NOTHING",
                (ids[sender], ids[receiver]),
            )
    conn.close()
    print("Done. Log in with any demo user, password: " + PASSWORD)


if __name__ == "__main__":
    main()