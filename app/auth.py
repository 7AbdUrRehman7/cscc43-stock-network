"""Sign up and log in (Abd)."""
import bcrypt
import psycopg2


def register(conn):
    print("\n--- Sign up ---")
    username = input("Username: ").strip()
    email = input("Email: ").strip()
    password = input("Password: ")
    if not username or not email or not password:
        print("All fields are required.")
        return None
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
        print("That username or email is already taken.")
        return None
    print(f"Account created. Welcome, {username}!")
    return {"user_id": user_id, "username": username}


def login(conn):
    print("\n--- Log in ---")
    username = input("Username: ").strip()
    password = input("Password: ")
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT user_id, password FROM Account WHERE username = %s", (username,)
        )
        row = cur.fetchone()
    if row and bcrypt.checkpw(password.encode(), row[1].encode()):
        print(f"Welcome back, {username}!")
        return {"user_id": row[0], "username": username}
    print("Wrong username or password.")
    return None
