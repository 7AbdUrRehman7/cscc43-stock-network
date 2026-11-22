"""Stock lists: private, shared with friends, or public (Kevin)."""


# ---------- stubs ----------
def show_my_lists(conn, user):
    print("\nMy stock lists (coming soon).")


def show_shared_lists(conn, user):
    print("\nShared & public stock lists (coming soon).")


def create_list(conn, user):
    print("\nCreate stock list (coming soon).")


def edit_list(conn, user):
    print("\nEdit stock list (coming soon).")


def delete_list(conn, user):
    print("\nDelete stock list (coming soon).")


# ---------- menu ----------
def menu(conn, user):
    while True:
        print("\n=== Stock Lists ===")
        print("1. My stock lists")
        print("2. Shared & public stock lists")
        print("3. Create a stock list")
        print("4. Edit a stock list")
        print("5. Delete a stock list")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            show_my_lists(conn, user)
        elif choice == "2":
            show_shared_lists(conn, user)
        elif choice == "3":
            create_list(conn, user)
        elif choice == "4":
            edit_list(conn, user)
        elif choice == "5":
            delete_list(conn, user)
        else:
            print("Please pick a number from the list.")