"""Sign up and log in (Abd)."""
import getpass
import bcrypt
import psycopg2
import terminal_ui


def register(conn):
    terminal_ui.clear_screen()
    print("\n--- Sign up ---")
    username = input("Username: ").strip()
    email = input("Email: ").strip()
    password = getpass.getpass("Password: ")
    if not username or not email or not password:
        return None, "All fields are required."

    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO Account (username, email, password) "
                "VALUES (%s, %s, %s) RETURNING user_id",
                (username, email, hashed),
            )
            user_id = cur.fetchone()[0]
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        return None, "That username or email is already taken."

    return {"user_id": user_id, "username": username}, f"Account created. Welcome, {username}!"


def login(conn):
    terminal_ui.clear_screen()
    print("\n--- Log in ---")
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT user_id, password FROM Account WHERE username = %s", (username,)
        )
        row = cur.fetchone()
    if row and bcrypt.checkpw(password.encode(), row[1].encode()):
        return {"user_id": row[0], "username": username}, f"Welcome back, {username}!"
    return None, "Wrong username or password."