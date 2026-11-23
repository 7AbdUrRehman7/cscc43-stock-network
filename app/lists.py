from decimal import Decimal

import prices


def ask_list_id(conn, user, prompt="List number: "):
    """Ask for a list id and make sure this user can view it."""
    text = input(prompt).strip()
    if not text.isdigit():
        print("Please enter the list number.")
        return None
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM StockList sl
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
            (int(text), me, me, me, me),
        )
        if cur.fetchone() is None:
            print("You don't have access to a list with that number.")
            return None
    return int(text)


def ask_shares(prompt):
    text = input(prompt).strip()
    if not text.isdigit() or int(text) <= 0:
        print("Please enter a whole number of shares, more than 0.")
        return None
    return int(text)


def _numbered_pick(rows, prompt):
    """Ask for a number from a printed list. Returns the chosen row or None."""
    text = input(prompt).strip()
    if not text.isdigit() or not (1 <= int(text) <= len(rows)):
        print("Please pick a number from the list.")
        return None
    return rows[int(text) - 1]


def _visibility_label(is_public, shared_count):
    """Derive Private / Shared / Public label from is_public and SharedWith count."""
    if is_public:
        return "Public"
    if shared_count > 0:
        return f"Shared ({shared_count} friend{'s' if shared_count != 1 else ''})"
    return "Private"


def open_list(conn, user):
    lid = ask_list_id(conn, user, "\nOpen list number (or Enter to go back): ")
    if lid is not None:
        list_menu(conn, user, lid)


# ---------- Get Lists ----------
def show_my_lists(conn, user):
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id,
                   sl.name,
                   sl.is_public,
                   COUNT(DISTINCT f.user_id1) AS shared_count,
                   COALESCE(SUM(c.shares * lp.close), 0) AS stock_value
            FROM StockList sl
            LEFT JOIN SharedWith sw
                   ON sw.list_id = sl.list_id
            LEFT JOIN Friends f
                   ON (f.user_id1 = LEAST(sl.user_id, sw.user_id)
                   AND f.user_id2 = GREATEST(sl.user_id, sw.user_id))
            LEFT JOIN Contains c ON c.list_id = sl.list_id
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = c.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE sl.user_id = %s
            GROUP BY sl.list_id, sl.name, sl.is_public
            ORDER BY sl.list_id
            """,
            (me,),
        )
        rows = cur.fetchall()

    if not rows:
        print("\nYou have no stock lists yet.")
        return
    
    print(f"\n{'No.':<5}{'Name':<25}{'Visibility':<22}{'Value':>14}")
    for lid, name, is_public, shared_count, stock in rows:
        status = _visibility_label(is_public, shared_count)
        print(f"{lid:<5}{name:<25}{status:<22}{stock:>14,.2f}")

    open_list(conn, user)


def show_shared_lists(conn, user):
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id, sl.name, a.username,
                   COALESCE(SUM(c.shares * lp.close), 0) AS stock_value
            FROM StockList sl
            JOIN SharedWith sw ON sw.list_id = sl.list_id
            JOIN Account a     ON a.user_id = sl.user_id
            JOIN Friends f     ON f.user_id1 = LEAST(sl.user_id, %s)
                              AND f.user_id2 = GREATEST(sl.user_id, %s)
            LEFT JOIN Contains c ON c.list_id = sl.list_id
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = c.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE sw.user_id = %s
              AND sl.is_public = FALSE
            GROUP BY sl.list_id, sl.name, a.username
            ORDER BY sl.list_id
            """,
            (me, me, me),
        )
        rows = cur.fetchall()
    if not rows:
        print("\nNo friends have shared a private list with you.")
        return
    
    print(f"\n{'No.':<5}{'Name':<25}{'Owner':<18}{'Value':>14}")
    for lid, name, owner, stock in rows:
        print(f"{lid:<5}{name:<25}{owner:<18}{stock:>14,.2f}")

    open_list(conn, user)


def show_public_lists(conn, user):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id, sl.name, a.username,
                   COALESCE(SUM(c.shares * lp.close), 0) AS stock_value
            FROM StockList sl
            JOIN Account a ON a.user_id = sl.user_id
            LEFT JOIN Contains c ON c.list_id = sl.list_id
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = c.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE sl.is_public = TRUE
            GROUP BY sl.list_id, sl.name, a.username
            ORDER BY sl.list_id
            """
        )
        rows = cur.fetchall()
    if not rows:
        print("\nNo public stock lists available.")
        return
    
    print(f"\n{'No.':<5}{'Name':<25}{'Owner':<18}{'Value':>14}")
    for lid, name, owner, stock in rows:
        print(f"{lid:<5}{name:<25}{owner:<18}{stock:>14,.2f}")

    open_list(conn, user)


def show_list_details(conn, user, list_id):
    """Display stocks + latest close valuation."""
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        # Access check: owner, public, or actively shared with an active friend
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
            (list_id, me, me, me, me),
        )
        header = cur.fetchone()
        if header is None:
            print("\nList not found.")
            return None

        list_name, is_public, owner_id, owner_name = header
        is_owner = owner_id == me

        # Show who it is shared with if the logged-in user is the owner
        shared_with = []
        if is_owner:
            cur.execute(
                """
                SELECT a.username
                FROM SharedWith sw
                JOIN Account a ON a.user_id = sw.user_id
                JOIN Friends f ON f.user_id1 = LEAST(%s, sw.user_id)
                              AND f.user_id2 = GREATEST(%s, sw.user_id)
                WHERE sw.list_id = %s
                ORDER BY a.username
                """,
                (me, me, list_id),
            )
            shared_with = [r[0] for r in cur.fetchall()]

        # Fetch stocks in the list alongside their latest closing price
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
        holdings = cur.fetchall()

    # Display list info
    if is_owner:
        visibility = _visibility_label(is_public, len(shared_with))
        if shared_with:
            visibility += f" ({', '.join(shared_with)})"
    else:
        visibility = "Public" if is_public else "Shared with you"

    print(f"\n=== {list_name} (by {owner_name}) ===")
    print(f"Visibility: {visibility}")
    total_stock = Decimal(0)
    if holdings:
        print(f"\n{'Symbol':<8}{'Shares':>8}{'Last close':>14}{'Value':>16}")
        for sym, shares, price, value in holdings:
            value = value or Decimal(0)
            total_stock += value
            print(f"{sym:<8}{shares:>8}{(price or 0):>14,.2f}{value:>16,.2f}")
    else:
        print("No stocks in this list.")
    print(f"\nTotal value: {total_stock:,.2f}")
    return is_owner


# ---------- Create and Manage Lists ----------
def create_list(conn, user):
    name = input("Stock list name: ").strip()
    if not name:
        print("The name can't be empty.")
        return
    if len(name) > 100:
        print("The name must be 100 characters or fewer.")
        return

    is_public = input("Make this list public? (y/N): ").strip().lower() == "y"
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM StockList WHERE user_id = %s AND name = %s",
            (me, name),
        )
        if cur.fetchone() is not None:
            print(f"You already have a stock list named '{name}'.")
            return
        cur.execute(
            "INSERT INTO StockList (name, is_public, user_id) VALUES (%s, %s, %s) RETURNING list_id",
            (name, is_public, me),
        )
        lid = cur.fetchone()[0]
    print(f"Stock list '{name}' created (number {lid}).")


def add_or_update_stock(conn, list_id):
    symbol = input("Stock symbol (like AAPL): ").strip().upper()
    shares = ask_shares("Number of shares: ")
    if not symbol or shares is None:
        return
    with conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM Stock WHERE symbol = %s", (symbol,))
        if cur.fetchone() is None:
            print(f"No stock with symbol '{symbol}'.")
            return
        cur.execute(
            "INSERT INTO Contains (list_id, symbol, shares) VALUES (%s, %s, %s) "
            "ON CONFLICT (list_id, symbol) DO UPDATE SET shares = EXCLUDED.shares",
            (list_id, symbol, shares),
        )
    print(f"Saved {shares} x {symbol} in list {list_id}.")


def remove_stock(conn, list_id):
    symbol = input("Stock symbol to remove: ").strip().upper()
    if not symbol:
        return
    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM Contains WHERE list_id = %s AND symbol = %s RETURNING 1",
            (list_id, symbol),
        )
        if cur.fetchone() is None:
            print(f"{symbol} is not in this list.")
            return
    print(f"Removed {symbol} from list {list_id}.")


def list_history(conn, list_id):
    """Pick one of the stocks in this list and show its price history."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT symbol FROM Contains WHERE list_id = %s ORDER BY symbol", (list_id,))
        symbols = [r[0] for r in cur.fetchall()]

    if not symbols:
        print("No stocks in this list yet.")
        return
    
    print("Stocks in this list: " + ", ".join(symbols))
    symbol = input("Which stock? ").strip().upper()
    if symbol not in symbols:
        print("That stock is not in this list.")
        return
    prices.show_history(conn, symbol)


# ---------- Sharing ----------
def _make_public(conn, user, list_id, list_name):
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE StockList SET is_public = TRUE WHERE list_id = %s AND user_id = %s",
            (list_id, user["user_id"]),
        )
    print(f"'{list_name}' is now Public.")


def _make_private(conn, user, list_id, list_name):
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE StockList SET is_public = FALSE WHERE list_id = %s AND user_id = %s",
            (list_id, user["user_id"]),
        )
        cur.execute("DELETE FROM SharedWith WHERE list_id = %s", (list_id,))
    print(f"'{list_name}' is now Private (all friend shares cleared).")


def _share_with_friend(conn, user, list_id, list_name, is_public):
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        # Fetch active friends not yet in SharedWith for this list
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
            (me, me, me, list_id),
        )
        candidates = cur.fetchall()

    if not candidates:
        print("No additional friends available to share with.")
        return

    print("\nFriends you can share with:")
    for i, (_, uname) in enumerate(candidates, 1):
        print(f"{i}. {uname}")

    f_pick = _numbered_pick(candidates, "Share with which friend? (number): ")
    if f_pick is None:
        return
    friend_id, friend_name = f_pick

    with conn, conn.cursor() as cur:
        # Ensure list is non-public when sharing specifically with friends
        if is_public:
            cur.execute(
                "UPDATE StockList SET is_public = FALSE WHERE list_id = %s AND user_id = %s",
                (list_id, me),
            )
        cur.execute(
            "INSERT INTO SharedWith (list_id, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (list_id, friend_id),
        )
    print(f"Shared '{list_name}' with {friend_name}.")


def _unshare_with_friend(conn, list_id, list_name, shared_friends):
    if not shared_friends:
        print("This list is not shared with any friends.")
        return

    print("\nCurrently shared with:")
    for i, (_, uname) in enumerate(shared_friends, 1):
        print(f"{i}. {uname}")

    u_pick = _numbered_pick(shared_friends, "Remove which friend? (number): ")
    if u_pick is None:
        return
    rem_id, rem_name = u_pick

    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM SharedWith WHERE list_id = %s AND user_id = %s",
            (list_id, rem_id),
        )
    print(f"Unshared '{list_name}' from {rem_name}.")


# ---------- Delete Lists ----------
def delete_list(conn, user, list_id):
    me = user["user_id"]
    if input("Delete this stock list? (y/n): ").strip().lower() != "y":
        print("Cancelled.")
        return False

    with conn, conn.cursor() as cur:
        cur.execute(
            "DELETE FROM StockList WHERE list_id = %s AND user_id = %s RETURNING name",
            (list_id, me),
        )
        row = cur.fetchone()
        if row is None:
            print("List could not be deleted.")
            return False

    print(f"Deleted stock list '{row[0]}'.")
    return True


# ---------- Menus ----------
def sharing_menu(conn, user, list_id):
    me = user["user_id"]
    while True:
        with conn, conn.cursor() as cur:
            cur.execute(
                "SELECT name, is_public FROM StockList WHERE list_id = %s AND user_id = %s",
                (list_id, me),
            )
            row = cur.fetchone()
            if row is None:
                return
            list_name, is_public = row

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
                (me, me, list_id),
            )
            shared_friends = cur.fetchall()

        print(f"\n=== Visibility & Sharing for '{list_name}' ===")
        print(f"Current status: {_visibility_label(is_public, len(shared_friends))}")
        if shared_friends:
            print("Shared with: " + ", ".join(u for _, u in shared_friends))

        print("\n1. Make Public (everyone can see)")
        print("2. Make Private (clear friend shares & hide from everyone)")
        print("3. Share with a friend")
        print("4. Unshare with a friend")
        print("0. Back")
        choice = input("Choose: ").strip()

        if choice == "0":
            return
        elif choice == "1":
            _make_public(conn, user, list_id, list_name)
        elif choice == "2":
            _make_private(conn, user, list_id, list_name)
        elif choice == "3":
            _share_with_friend(conn, user, list_id, list_name, is_public)
        elif choice == "4":
            _unshare_with_friend(conn, list_id, list_name, shared_friends)
        else:
            print("Please pick a number from the list.")

            
def list_menu(conn, user, list_id):
    while True:
        is_owner = show_list_details(conn, user, list_id)
        if is_owner is None:
            return
        if is_owner:
            print("\n1. Add or update stock")
            print("2. Remove stock")
            print("3. Visibility & friend sharing")
            print("4. Price history of a stock")
            print("5. Delete stock list")
            print("0. Back")
            choice = input("Choose: ").strip()
            if choice == "0":
                return
            elif choice == "1":
                add_or_update_stock(conn, list_id)
            elif choice == "2":
                remove_stock(conn, list_id)
            elif choice == "3":
                sharing_menu(conn, user, list_id)
            elif choice == "4":
                list_history(conn, list_id)
            elif choice == "5":
                if delete_list(conn, user, list_id):
                    return
            else:
                print("Please pick a number from the list.")
        else:
            print("\n1. Price history of a stock")
            print("0. Back")
            choice = input("Choose: ").strip()
            if choice == "0":
                return
            elif choice == "1":
                list_history(conn, list_id)
            else:
                print("Please pick a number from the list.")


def menu(conn, user):
    while True:
        print("\n=== Stock Lists ===")
        print("1. See my stock lists")
        print("2. Lists shared with me")
        print("3. Public stock lists")
        print("4. Create a stock list")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            show_my_lists(conn, user)
        elif choice == "2":
            show_shared_lists(conn, user)
        elif choice == "3":
            show_public_lists(conn, user)
        elif choice == "4":
            create_list(conn, user)
        else:
            print("Please pick a number from the list.")