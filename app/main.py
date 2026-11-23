"""
To add a menu: write a file in app/ with a function  menu(conn, user)
then add one line to MENUS below. Do not edit other people's files.
"""
import importlib
from reqs import db
import auth
import terminal_ui

# (menu label, module name). The module must have: menu(conn, user)
MENUS = [
    ("My portfolios",        "portfolio"),   # Abd
    ("Stock prices",         "prices"),      # Abd
    ("Friends",              "friends"),     # Abd
    ("Stock lists",          "lists"),       # Kevin
    ("Stock statistics",     "stats"),       # Kevin
    ("Price prediction",     "predict"),     # Kevin
]


def run_menu(conn, user, module_name):
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as e:
        if e.name != module_name:
            raise
        return "Coming soon."
    module.menu(conn, user)
    return ""


def logged_in_menu(conn, user, message=""):
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print(f"\n=== Main menu (logged in as {user['username']}) ===")
        for i, (label, _) in enumerate(MENUS, 1):
            print(f"{i}. {label}")
        print("0. Log out")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        if choice.isdigit() and 1 <= int(choice) <= len(MENUS):
            message = run_menu(conn, user, MENUS[int(choice) - 1][1])
        else:
            message = "Please pick a number from the list."


def main():
    conn = db.get_conn()
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print("=== A Social Network for Stocks ===")
        print("\n1. Sign up\n2. Log in\n0. Exit")
        choice = input("Choose: ").strip()
        if choice == "0":
            break
        elif choice == "1":
            user, message = auth.register(conn)
        elif choice == "2":
            user, message = auth.login(conn)
        else:
            message = "Please pick 0, 1 or 2."
            continue

        if user:
            logged_in_menu(conn, user, message)
            message = ""

    conn.close()
    terminal_ui.clear_screen()
    print("Bye!")


if __name__ == "__main__":
    main()