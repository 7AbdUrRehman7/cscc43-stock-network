"""Start the app: python app/main.py

To add a menu: write a file in app/ with a function  menu(conn, user)
then add one line to MENUS below. Do not edit other people's files.
"""
import importlib
import db
import auth

# (menu label, module name). The module must have: menu(conn, user)
MENUS = [
    ("My portfolios",        "portfolio"),   # Abd
    ("Stock prices",         "prices"),      # Abd
    ("Friends",              "friends"),     # Abd
    ("Stock lists",          "lists"),       # Kevin
    ("Reviews",              "reviews"),     # Kevin
    ("Stock statistics",     "stats"),       # Kevin
    ("Price prediction",     "predict"),     # Kevin
]


def run_menu(conn, user, module_name):
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as e:
        if e.name != module_name:
            raise
        print("\nComing soon.")
        return
    module.menu(conn, user)


def logged_in_menu(conn, user):
    while True:
        print(f"\n=== Main menu (logged in as {user['username']}) ===")
        for i, (label, _) in enumerate(MENUS, 1):
            print(f"{i}. {label}")
        print("0. Log out")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(MENUS):
            run_menu(conn, user, MENUS[int(choice) - 1][1])
        else:
            print("Please pick a number from the list.")


def main():
    conn = db.get_conn()
    print("=== A Social Network for Stocks ===")
    while True:
        print("\n1. Sign up\n2. Log in\n0. Exit")
        choice = input("Choose: ").strip()
        if choice == "0":
            break
        elif choice == "1":
            user = auth.register(conn)
        elif choice == "2":
            user = auth.login(conn)
        else:
            print("Please pick 0, 1 or 2.")
            continue
        if user:
            logged_in_menu(conn, user)
    conn.close()
    print("Bye!")


if __name__ == "__main__":
    main()
