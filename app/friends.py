"""Friends: send, accept, reject and remove (Abd).

Tables used:
  Friends(user_id1, user_id2)   one row per friend pair, smaller id first
  FriendRequest(sender_id, receiver_id, status, updated_at)
     status: pending, accepted, rejected, removed
Every query below is limited to the logged-in user, so nobody can see
another person's friends or requests.
"""
import terminal_ui

WAIT_MINUTES = 5  # wait after a rejection or a removal before asking again


def _pair(a, b):
    """Friends rows always store the smaller user id first."""
    return (a, b) if a < b else (b, a)


def _print_friends_list(friends):
    print("\nYour friends:")
    for i, (_, name) in enumerate(friends, 1):
        print(f"{i}. {name}")


# ---------- lists ----------
def get_friends(conn, user):
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT a.user_id, a.username
            FROM Friends f
            JOIN Account a ON a.user_id = CASE WHEN f.user_id1 = %s THEN f.user_id2
                                               ELSE f.user_id1 END
            WHERE f.user_id1 = %s OR f.user_id2 = %s
            ORDER BY a.username
            """,
            (me, me, me),
        )
        return cur.fetchall()


def show_friends(conn, user):
    friends = get_friends(conn, user)
    if not friends:
        return "You have no friends yet."

    terminal_ui.clear_screen()
    _print_friends_list(friends)
    input("\nPress Enter to go back...")
    return ""


def get_received(conn, user):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.sender_id, a.username, r.updated_at
            FROM FriendRequest r JOIN Account a ON a.user_id = r.sender_id
            WHERE r.receiver_id = %s AND r.status = 'pending'
            ORDER BY r.updated_at
            """,
            (user["user_id"],),
        )
        return cur.fetchall()


def show_sent(conn, user):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT a.username, r.updated_at
            FROM FriendRequest r JOIN Account a ON a.user_id = r.receiver_id
            WHERE r.sender_id = %s AND r.status = 'pending'
            ORDER BY r.updated_at
            """,
            (user["user_id"],),
        )
        rows = cur.fetchall()

    if not rows:
        return "You have no waiting requests."

    terminal_ui.clear_screen()
    print("\nRequests you sent (waiting for an answer):")
    for name, when in rows:
        print(f"- {name}  (sent {when:%Y-%m-%d %H:%M})")
    input("\nPress Enter to go back...")
    return ""


# ---------- send ----------
def send_request(conn, user):
    name = input("\nUsername to send a request to: ").strip()
    if not name:
        return ""

    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute("SELECT user_id FROM Account WHERE username = %s", (name,))
        row = cur.fetchone()
        if row is None:
            return "No user with that username."

        other = row[0]
        if other == me:
            return "You can't send a request to yourself."

        a, b = _pair(me, other)
        cur.execute("SELECT 1 FROM Friends WHERE user_id1 = %s AND user_id2 = %s", (a, b))
        if cur.fetchone():
            return f"You and {name} are already friends."

        # Look at old requests between the two of us, in both directions.
        cur.execute(
            """
            SELECT sender_id, status,
                   EXTRACT(EPOCH FROM (updated_at + %s * interval '1 minute' - now()))
            FROM FriendRequest
            WHERE (sender_id = %s AND receiver_id = %s)
               OR (sender_id = %s AND receiver_id = %s)
            """,
            (WAIT_MINUTES, me, other, other, me),
        )
        for sender, status, seconds_left in cur.fetchall():
            if status == "pending" and sender == other:
                return f"{name} already sent you a request. Accept it under 'Requests I received'."
            if status == "pending" and sender == me:
                return f"You already sent {name} a request. Wait for the answer."
            # 5-minute wait: after a removal (either person) or after they rejected you
            if seconds_left > 0 and (status == "removed" or (status == "rejected" and sender == me)):
                return f"Please wait {int(seconds_left // 60) + 1} more minute(s) before asking {name} again."

        # The database also enforces the rules: a new row, or an old
        # rejected/removed row older than 5 minutes turned back into pending.
        cur.execute(
            """
            INSERT INTO FriendRequest (sender_id, receiver_id, status, updated_at)
            VALUES (%s, %s, 'pending', now())
            ON CONFLICT (sender_id, receiver_id) DO UPDATE
                SET status = 'pending', updated_at = now()
                WHERE FriendRequest.status IN ('rejected', 'removed')
                  AND FriendRequest.updated_at <= now() - %s * interval '1 minute'
            RETURNING status
            """,
            (me, other, WAIT_MINUTES),
        )
        if cur.fetchone() is None:
            return "The request could not be sent."

    return f"Friend request sent to {name}."


# ---------- answer requests ----------
def answer_requests(conn, user):
    rows = get_received(conn, user)
    if not rows:
        return "No requests waiting for you."

    terminal_ui.clear_screen()
    print("\nRequests you received:")
    for i, (_, name, when) in enumerate(rows, 1):
        print(f"{i}. {name}  (sent {when:%Y-%m-%d %H:%M})")

    pick, msg = terminal_ui.numbered_pick(rows, "Which request? (number): ")
    if pick is None:
        return msg

    sender_id, name, _ = pick
    action = input(f"Accept or reject {name}? (a/r): ").strip().lower()
    if action not in ("a", "r"):
        return "Please type a or r."

    me = user["user_id"]
    with conn, conn.cursor() as cur:
        new_status = "accepted" if action == "a" else "rejected"
        cur.execute(
            "UPDATE FriendRequest SET status = %s, updated_at = now() "
            "WHERE sender_id = %s AND receiver_id = %s AND status = 'pending' RETURNING 1",
            (new_status, sender_id, me),
        )
        if cur.fetchone() is None:
            return "That request is no longer waiting."

        if action == "a":
            a, b = _pair(me, sender_id)
            cur.execute(
                "INSERT INTO Friends (user_id1, user_id2) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (a, b),
            )

    return f"You are now friends with {name}." if action == "a" else f"Request from {name} rejected."


# ---------- remove ----------
def remove_friend(conn, user):
    friends = get_friends(conn, user)
    if not friends:
        return "You have no friends yet."

    terminal_ui.clear_screen()
    _print_friends_list(friends)

    pick, msg = terminal_ui.numbered_pick(friends, "Which friend to remove? (number): ")
    if pick is None:
        return msg

    friend_id, name = pick
    if input(f"Remove {name} from your friends? (y/n): ").strip().lower() != "y":
        return "Cancelled."

    me = user["user_id"]
    a, b = _pair(me, friend_id)
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM Friends WHERE user_id1 = %s AND user_id2 = %s RETURNING 1", (a, b))
        if cur.fetchone() is None:
            return "You are not friends with that person."

        # Keep a record so the 5-minute wait can be checked.
        cur.execute(
            "UPDATE FriendRequest SET status = 'removed', updated_at = now() "
            "WHERE status = 'accepted' AND ((sender_id = %s AND receiver_id = %s) "
            "OR (sender_id = %s AND receiver_id = %s))",
            (me, friend_id, friend_id, me),
        )

    return f"{name} was removed from your friends. You can send a new request in {WAIT_MINUTES} minutes."


# ---------- menu ----------
def menu(conn, user):
    message = ""
    while True:
        waiting = len(get_received(conn, user))
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print("\n=== Friends ===")
        print("1. My friends")
        print(f"2. Requests I received ({waiting} waiting)")
        print("3. Requests I sent")
        print("4. Send a friend request")
        print("5. Remove a friend")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            message = show_friends(conn, user)
        elif choice == "2":
            message = answer_requests(conn, user)
        elif choice == "3":
            message = show_sent(conn, user)
        elif choice == "4":
            message = send_request(conn, user)
        elif choice == "5":
            message = remove_friend(conn, user)
        else:
            message = "Please pick a number from the list."