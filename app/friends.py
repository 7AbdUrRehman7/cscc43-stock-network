"""Friends: send, accept, reject and remove (Abd).

Tables used:
  Friends(user_id1, user_id2)   one row per friend pair, smaller id first
  FriendRequest(sender_id, receiver_id, status, updated_at)
     status: pending, accepted, rejected, removed
Every query below is limited to the logged-in user, so nobody can see
another person's friends or requests.
"""

WAIT_MINUTES = 5  # wait after a rejection or a removal before asking again


def _pair(a, b):
    """Friends rows always store the smaller user id first."""
    return (a, b) if a < b else (b, a)


def _numbered_pick(rows, prompt):
    """Ask for a number from a printed list. Returns the chosen row or None."""
    text = input(prompt).strip()
    if not text.isdigit() or not (1 <= int(text) <= len(rows)):
        print("Please pick a number from the list.")
        return None
    return rows[int(text) - 1]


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
        print("\nYou have no friends yet.")
        return friends
    print("\nYour friends:")
    for i, (_, name) in enumerate(friends, 1):
        print(f"{i}. {name}")
    return friends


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
        print("\nYou have no waiting requests.")
        return
    print("\nRequests you sent (waiting for an answer):")
    for name, when in rows:
        print(f"- {name}  (sent {when:%Y-%m-%d %H:%M})")


# ---------- send ----------
def send_request(conn, user):
    name = input("Username to send a request to: ").strip()
    if not name:
        return
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        cur.execute("SELECT user_id FROM Account WHERE username = %s", (name,))
        row = cur.fetchone()
        if row is None:
            print("No user with that username.")
            return
        other = row[0]
        if other == me:
            print("You can't send a request to yourself.")
            return
        a, b = _pair(me, other)
        cur.execute("SELECT 1 FROM Friends WHERE user_id1 = %s AND user_id2 = %s", (a, b))
        if cur.fetchone():
            print(f"You and {name} are already friends.")
            return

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
                print(f"{name} already sent you a request. Accept it under 'Requests I received'.")
                return
            if status == "pending" and sender == me:
                print(f"You already sent {name} a request. Wait for the answer.")
                return
            # 5-minute wait: after a removal (either person) or after they rejected you
            if seconds_left > 0 and (status == "removed" or (status == "rejected" and sender == me)):
                print(f"Please wait {int(seconds_left // 60) + 1} more minute(s) before asking {name} again.")
                return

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
            print("The request could not be sent.")
            return
    print(f"Friend request sent to {name}.")


# ---------- answer requests ----------
def answer_requests(conn, user):
    rows = get_received(conn, user)
    if not rows:
        print("\nNo requests waiting for you.")
        return
    print("\nRequests you received:")
    for i, (_, name, when) in enumerate(rows, 1):
        print(f"{i}. {name}  (sent {when:%Y-%m-%d %H:%M})")
    pick = _numbered_pick(rows, "Which request? (number): ")
    if pick is None:
        return
    sender_id, name, _ = pick
    action = input(f"Accept or reject {name}? (a/r): ").strip().lower()
    if action not in ("a", "r"):
        print("Please type a or r.")
        return
    me = user["user_id"]
    with conn, conn.cursor() as cur:
        new_status = "accepted" if action == "a" else "rejected"
        cur.execute(
            "UPDATE FriendRequest SET status = %s, updated_at = now() "
            "WHERE sender_id = %s AND receiver_id = %s AND status = 'pending' RETURNING 1",
            (new_status, sender_id, me),
        )
        if cur.fetchone() is None:
            print("That request is no longer waiting.")
            return
        if action == "a":
            a, b = _pair(me, sender_id)
            cur.execute(
                "INSERT INTO Friends (user_id1, user_id2) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (a, b),
            )
    print(f"You are now friends with {name}." if action == "a" else f"Request from {name} rejected.")


# ---------- remove ----------
def remove_friend(conn, user):
    friends = show_friends(conn, user)
    if not friends:
        return
    pick = _numbered_pick(friends, "Which friend to remove? (number): ")
    if pick is None:
        return
    friend_id, name = pick
    if input(f"Remove {name} from your friends? (y/n): ").strip().lower() != "y":
        print("Cancelled.")
        return
    me = user["user_id"]
    a, b = _pair(me, friend_id)
    with conn, conn.cursor() as cur:
        cur.execute("DELETE FROM Friends WHERE user_id1 = %s AND user_id2 = %s RETURNING 1", (a, b))
        if cur.fetchone() is None:
            print("You are not friends with that person.")
            return
        # Keep a record so the 5-minute wait can be checked.
        cur.execute(
            "UPDATE FriendRequest SET status = 'removed', updated_at = now() "
            "WHERE status = 'accepted' AND ((sender_id = %s AND receiver_id = %s) "
            "OR (sender_id = %s AND receiver_id = %s))",
            (me, friend_id, friend_id, me),
        )
    print(f"{name} was removed from your friends. You can send a new request in {WAIT_MINUTES} minutes.")


# ---------- menu ----------
def menu(conn, user):
    while True:
        waiting = len(get_received(conn, user))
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
            show_friends(conn, user)
        elif choice == "2":
            answer_requests(conn, user)
        elif choice == "3":
            show_sent(conn, user)
        elif choice == "4":
            send_request(conn, user)
        elif choice == "5":
            remove_friend(conn, user)
        else:
            print("Please pick a number from the list.")
