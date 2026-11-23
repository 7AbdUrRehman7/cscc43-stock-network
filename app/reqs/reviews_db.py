def get_visible_reviews(conn, list_id, user_id, is_public, is_owner):
    """Return list of (reviewer_id, username, text, created_at, edited_at) visible to user_id."""
    with conn, conn.cursor() as cur:
        if is_public or is_owner:
            cur.execute(
                """
                SELECT r.user_id, a.username, r.text, r.created_at, r.edited_at
                FROM Review r
                JOIN Account a ON a.user_id = r.user_id
                WHERE r.list_id = %s
                ORDER BY (r.user_id = %s) DESC, r.created_at DESC
                """,
                (list_id, user_id),
            )
        else:
            cur.execute(
                """
                SELECT r.user_id, a.username, r.text, r.created_at, r.edited_at
                FROM Review r
                JOIN Account a ON a.user_id = r.user_id
                WHERE r.list_id = %s
                  AND r.user_id = %s
                """,
                (list_id, user_id),
            )
        return cur.fetchall()


def update_review(conn, user_id, list_id, text):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO Review (user_id, list_id, text)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id, list_id)
            DO UPDATE SET text = EXCLUDED.text,
                          edited_at = now()
            """,
            (user_id, list_id, text),
        )


def delete_review(conn, list_id, reviewer_id):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM Review
            WHERE list_id = %s AND user_id = %s
            RETURNING 1
            """,
            (list_id, reviewer_id),
        )
        return cur.fetchone() is not None