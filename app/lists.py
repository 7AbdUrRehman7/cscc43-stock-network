"""Stock lists: private, shared with friends, or public (Kevin).

Tables used:
  StockList(list_id, name, is_public, user_id)
  Contains(list_id, symbol, shares)
  SharedWith(list_id, user_id)
  Stock(symbol, company_name)
  DailyPrice(symbol, date, open, high, low, close, volume)
  Friends(user_id1, user_id2)
  Account(user_id, username, email, password)
"""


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


# ---------- Get Lists ----------
def get_my_lists(conn, user):
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT sl.list_id,
                   sl.name,
                   sl.is_public,
                   COUNT(f.user_id1) AS shared_count
            FROM StockList sl
            LEFT JOIN SharedWith sw
                   ON sw.list_id = sl.list_id
            LEFT JOIN Friends f
                   ON (f.user_id1 = LEAST(sl.user_id, sw.user_id)
                   AND f.user_id2 = GREATEST(sl.user_id, sw.user_id))
            WHERE sl.user_id = %s
            GROUP BY sl.list_id, sl.name, sl.is_public
            ORDER BY sl.list_id
            """,
            [me],
        )
        return cur.fetchall()


def show_my_lists(conn, user):
    rows = get_my_lists(conn, user)
    if not rows:
        print("\nYou don't have any stock lists yet.")
        return
    print("\nYour stock lists:")
    for i, (_, name, is_public, shared_count) in enumerate(rows, 1):
        status = _visibility_label(is_public, shared_count)
        print(f"{i}. {name}  [{status}]")

    if input("\nInspect a list? (y/n): ").strip().lower() == "y":
        pick = _numbered_pick(rows, "Which list? (number): ")
        if pick:
            show_list_details(conn, user, pick[0])


def get_shared_with_me(conn, user):
    me = user["user_id"]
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
            ORDER BY a.username, sl.name
            """,
            (me, me, me),
        )
        return cur.fetchall()


def show_shared_lists(conn, user):
    rows = get_shared_with_me(conn, user)
    if not rows:
        print("\nNo friends have shared a private list with you.")
        return
    print("\nLists shared with you:")
    for i, (_, name, owner) in enumerate(rows, 1):
        print(f"{i}. {name}  (by {owner})")

    if input("\nInspect a list? (y/n): ").strip().lower() == "y":
        pick = _numbered_pick(rows, "Which list? (number): ")
        if pick:
            show_list_details(conn, user, pick[0])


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
        return cur.fetchall()


def show_public_lists(conn, user):
    rows = get_public_lists(conn)
    if not rows:
        print("\nNo public stock lists available.")
        return
    print("\nPublic stock lists:")
    for i, (_, name, owner) in enumerate(rows, 1):
        print(f"{i}. {name}  (by {owner})")

    if input("\nInspect a list? (y/n): ").strip().lower() == "y":
        pick = _numbered_pick(rows, "Which list? (number): ")
        if pick:
            show_list_details(conn, user, pick[0])


def show_list_details(conn, user, list_id):
    """Verify access permission and display stocks + latest close valuation."""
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
            print("\nList not found or you do not have permission to view it.")
            return

        list_name, is_public, owner_id, owner_name = header

        # Show who it is shared with if the logged-in user is the owner
        shared_with = []
        if owner_id == me:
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
            SELECT c.symbol,
                   s.company_name,
                   c.shares,
                   lp.close,
                   lp.date
            FROM Contains c
            JOIN Stock s ON s.symbol = c.symbol
            LEFT JOIN (
                SELECT DISTINCT ON (symbol) symbol, close, date
                FROM DailyPrice
                ORDER BY symbol, date DESC
            ) lp ON lp.symbol = c.symbol
            WHERE c.list_id = %s
            ORDER BY c.symbol
            """,
            (list_id,),
        )
        items = cur.fetchall()

    print(f"\n=== {list_name} (by {owner_name}) ===")
    if owner_id == me:
        status = _visibility_label(is_public, len(shared_with))
        print(f"Visibility: {status}")
        if shared_with:
            print(f"Shared with: {', '.join(shared_with)}")
    else:
        print(f"Visibility: {'Public' if is_public else 'Shared with you'}")

    if not items:
        print("This list has no stocks yet.")
        return

    print(f"\n{'Symbol':<8} {'Company':<26} {'Shares':>10} {'Last Close':>12} {'Value':>14}")
    print("-" * 74)
    total_value = 0.0
    for symbol, company, shares, close_price, _ in items:
        comp_display = (company[:23] + "...") if len(company) > 26 else company
        if close_price is not None:
            val = float(shares) * float(close_price)
            total_value += val
            print(f"{symbol:<8} {comp_display:<26} {float(shares):>10.2f} ${float(close_price):>11.2f} ${val:>13.2f}")
        else:
            print(f"{symbol:<8} {comp_display:<26} {float(shares):>10.2f} {'N/A':>12} {'N/A':>14}")
    print("-" * 74)
    print(f"{'Total Estimated Value:':<58} ${total_value:>13.2f}")


# ---------- Phase 2–4 Stubs ----------
def create_list(conn, user):
    print("\nCreate stock list (coming in Phase 2).")


def manage_stocks(conn, user):
    print("\nAdd/remove stocks in a list (coming in Phase 2).")


def manage_sharing(conn, user):
    print("\nChange visibility / share with friends (coming in Phase 3).")


def delete_list(conn, user):
    print("\nDelete stock list (coming in Phase 4).")


# ---------- menu ----------
def menu(conn, user):
    while True:
        print("\n=== Stock Lists ===")
        print("1. My stock lists")
        print("2. Lists shared with me")
        print("3. Public stock lists")
        print("4. Create a stock list")
        print("5. Add or remove stocks in my list")
        print("6. Visibility & friend sharing")
        print("7. Delete a stock list")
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
        elif choice == "5":
            manage_stocks(conn, user)
        elif choice == "6":
            manage_sharing(conn, user)
        elif choice == "7":
            delete_list(conn, user)
        else:
            print("Please pick a number from the list.")