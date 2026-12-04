from decimal import Decimal

from reqs import lists_db
import predict
import prices
import reviews
import stats
import terminal_ui


def ask_list_id(conn, user, prompt="List number: "):
    """Ask for a list id and make sure this user can view it."""
    text = input(prompt).strip()
    if not text:
        return None, ""

    if not text.isdigit():
        return None, "Please enter the list number."

    if lists_db.get_list_header(conn, int(text), user["user_id"]) is None:
        return None, "You don't have access to a list with that number."

    return int(text), ""


def ask_shares(prompt):
    text = input(prompt).strip()
    if not text.isdigit() or int(text) <= 0:
        return None, "Please enter a whole number of shares, more than 0."
    return int(text), ""


def _visibility_label(is_public, shared_count):
    """Derive Private / Shared / Public label from is_public and SharedWith count."""
    if is_public:
        return "Public"
    if shared_count > 0:
        return f"Shared ({shared_count} friend{'s' if shared_count != 1 else ''})"
    return "Private"


def open_list(conn, user):
    lid, msg = ask_list_id(conn, user, "\nOpen list number (or Enter to go back): ")
    if lid is not None:
        return list_menu(conn, user, lid)
    return msg


def print_other_lists(conn, user, rows, empty_msg):
    if not rows:
        return empty_msg

    terminal_ui.clear_screen()
    print(f"\n{'No.':<5}{'Name':<25}{'Owner':<18}{'Value':>14}")
    for lid, name, owner, stock in rows:
        print(f"{lid:<5}{name:<25}{owner:<18}{stock:>14,.2f}")

    return open_list(conn, user)


# ---------- Get Lists ----------
def show_my_lists(conn, user):
    rows = lists_db.get_my_lists(conn, user["user_id"])
    if not rows:
        return "You have no stock lists yet."

    terminal_ui.clear_screen()
    print(f"\n{'No.':<5}{'Name':<25}{'Visibility':<22}{'Value':>14}")
    for lid, name, is_public, shared_count, stock in rows:
        status = _visibility_label(is_public, shared_count)
        print(f"{lid:<5}{name:<25}{status:<22}{stock:>14,.2f}")

    return open_list(conn, user)


def show_shared_lists(conn, user):
    rows = lists_db.get_shared_lists(conn, user["user_id"])
    return print_other_lists(conn, user, rows, "No friends have shared a private list with you.")


def show_public_lists(conn, user):
    rows = lists_db.get_public_lists(conn)
    return print_other_lists(conn, user, rows, "No public stock lists available.")


def show_list_details(conn, user, list_id):
    """Display stocks + latest close valuation."""
    me = user["user_id"]
    header = lists_db.get_list_header(conn, list_id, me)
    if header is None:
        return None

    list_name, is_public, owner_id, owner_name = header
    is_owner = owner_id == me

    holdings = lists_db.get_list_holdings(conn, list_id)

    if is_owner:
        shared_with = []
        for _, uname in lists_db.get_shared_friends(conn, list_id, me):
            shared_with.append(uname)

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
    terminal_ui.clear_screen()
    print("\n=== Create a Stock List ===")
    name = input("Stock list name: ").strip()

    if not name:
        return "The name can't be empty."

    if len(name) > 100:
        return "The name must be 100 characters or fewer."

    is_public = input("Make this list public? (y/N): ").strip().lower() == "y"

    me = user["user_id"]
    if lists_db.list_name_exists(conn, me, name):
        return f"You already have a stock list named '{name}'."

    lid = lists_db.create_list(conn, name, is_public, me)
    return f"Stock list '{name}' created (number {lid})."


def add_or_update_stock(conn, list_id):
    symbol = input("Stock symbol (like AAPL): ").strip().upper()
    if not symbol:
        return ""

    shares, msg = ask_shares("Number of shares: ")
    if shares is None:
        return msg

    if not lists_db.stock_exists(conn, symbol):
        return f"No stock with symbol '{symbol}'."

    lists_db.update_list_stock(conn, list_id, symbol, shares)
    return f"Saved {shares} x {symbol} in list {list_id}."


def remove_stock(conn, list_id):
    symbol = input("Stock symbol to remove: ").strip().upper()

    if not symbol:
        return ""

    if not lists_db.delete_list_stock(conn, list_id, symbol):
        return f"{symbol} is not in this list."

    return f"Removed {symbol} from list {list_id}."


def list_history(conn, list_id):
    """Pick one of the stocks in this list and show its price history."""
    symbols = lists_db.get_list_symbols(conn, list_id)
    if not symbols:
        return "No stocks in this list yet."

    terminal_ui.clear_screen()
    print("\nStocks in this list: " + ", ".join(symbols))
    symbol = input("Which stock? ").strip().upper()
    if not symbol:
        return ""

    if symbol not in symbols:
        return "That stock is not in this list."

    terminal_ui.clear_screen()
    prices.show_history(conn, symbol)
    input("\nPress Enter to go back...")
    return ""


# ---------- Statistics and Predictions ----------


def list_statistics(conn, user, list_id):
    """Display COV, Beta, covariance, and correlation matrices for stocks in this list."""
    header = lists_db.get_list_header(conn, list_id, user["user_id"])
    if header is None:
        return "List not found."

    list_name = header[0]
    symbols = lists_db.get_list_symbols(conn, list_id)
    terminal_ui.clear_screen()
    return stats.show_collection_stats(conn, list_name, symbols)


def list_prediction(conn, list_id):
    """Pick one of the stocks in this list and show its future price forecast."""
    symbols = lists_db.get_list_symbols(conn, list_id)
    if not symbols:
        return "No stocks in this list yet."

    terminal_ui.clear_screen()
    print("\nStocks in this list: " + ", ".join(symbols))
    symbol = input("Which stock? ").strip().upper()
    if not symbol:
        return ""

    if symbol not in symbols:
        return "That stock is not in this list."

    return predict.show_prediction(conn, symbol)
    

# ---------- Sharing ----------
def _make_public(conn, user, list_id, list_name):
    lists_db.set_list_visibility(conn, list_id, user["user_id"], True)
    return f"'{list_name}' is now Public."


def _make_private(conn, user, list_id, list_name):
    lists_db.set_list_visibility(conn, list_id, user["user_id"], False)
    return f"'{list_name}' is now Private (all friend shares cleared)."


def _share_with_friend(conn, user, list_id, list_name, is_public):
    me = user["user_id"]
    candidates = lists_db.get_share_candidates(conn, list_id, me)
    if not candidates:
        return "No additional friends available to share with."

    if is_public:
        confirm = input(
            "\nThis list is currently Public. Sharing with a friend will make it a Shared list. Continue? (y/n): "
        ).strip().lower()
        if confirm != "y":
            return "Cancelled."

    print("\nFriends you can share with:")
    for i, (_, uname) in enumerate(candidates, 1):
        print(f"{i}. {uname}")

    f_pick, msg = terminal_ui.numbered_pick(candidates, "Share with which friend? (number): ")
    if f_pick is None:
        return msg

    friend_id, friend_name = f_pick

    lists_db.share_list_with_friend(conn, list_id, me, friend_id)
    return f"Shared '{list_name}' with {friend_name}."


def _unshare_with_friend(conn, list_id, list_name, shared_friends):
    if not shared_friends:
        return "This list is not shared with any friends."

    print("\nCurrently shared with:")
    for i, (_, uname) in enumerate(shared_friends, 1):
        print(f"{i}. {uname}")

    u_pick, msg = terminal_ui.numbered_pick(shared_friends, "Remove which friend? (number): ")
    if u_pick is None:
        return msg

    rem_id, rem_name = u_pick

    lists_db.unshare_list_with_friend(conn, list_id, rem_id)
    return f"Unshared '{list_name}' from {rem_name}."


# ---------- Delete Lists ----------
def delete_list(conn, user, list_id):
    me = user["user_id"]
    if input("Delete this stock list? (y/n): ").strip().lower() != "y":
        return False, "Cancelled."

    deleted_name = lists_db.delete_user_list(conn, list_id, me)
    if deleted_name is None:
        return False, "List could not be deleted."

    return True, f"Deleted stock list '{deleted_name}'."


# ---------- Menus ----------
def sharing_menu(conn, user, list_id):
    me = user["user_id"]
    message = ""
    while True:
        header = lists_db.get_list_header(conn, list_id, me)
        if header is None or header[2] != me:
            return "List not found."
        list_name, is_public = header[0], header[1]
        shared_friends = lists_db.get_shared_friends(conn, list_id, me)

        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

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
            return ""
        elif choice == "1":
            message = _make_public(conn, user, list_id, list_name)
        elif choice == "2":
            message = _make_private(conn, user, list_id, list_name)
        elif choice == "3":
            message = _share_with_friend(conn, user, list_id, list_name, is_public)
        elif choice == "4":
            message = _unshare_with_friend(conn, list_id, list_name, shared_friends)
        else:
            message = "Please pick a number from the list."


def list_menu(conn, user, list_id):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        is_owner = show_list_details(conn, user, list_id)
        if is_owner is None:
            return "List not found."

        if is_owner:
            print("\n1. Add or update stock")
            print("2. Remove stock")
            print("3. Visibility & friend sharing")
            print("4. Price history")
            print("5. Stock statistics")
            print("6. Stock Predictions")
            print("7. Reviews")
            print("8. Delete stock list")
            print("0. Back")
            choice = input("Choose: ").strip()
            if choice == "0":
                return ""
            elif choice == "1":
                message = add_or_update_stock(conn, list_id)
            elif choice == "2":
                message = remove_stock(conn, list_id)
            elif choice == "3":
                message = sharing_menu(conn, user, list_id)
            elif choice == "4":
                message = list_history(conn, list_id)
            elif choice == "5":
                message = list_statistics(conn, user, list_id)
            elif choice == "6":
                message = list_prediction(conn, list_id)
            elif choice == "7":
                message = reviews.reviews_menu(conn, user, list_id)
            elif choice == "8":
                deleted, message = delete_list(conn, user, list_id)
                if deleted:
                    return message
            else:
                message = "Please pick a number from the list."
        else:
            print("\n1. Price history of a stock")
            print("2. Stock statistics")
            print("3. Predict future price of a stock")
            print("4. Reviews")
            print("0. Back")
            choice = input("Choose: ").strip()
            if choice == "0":
                return ""
            elif choice == "1":
                message = list_history(conn, list_id)
            elif choice == "2":
                message = list_statistics(conn, user, list_id)
            elif choice == "3":
                message = list_prediction(conn, list_id)
            elif choice == "4":
                message = reviews.reviews_menu(conn, user, list_id)
            else:
                message = "Please pick a number from the list."


def menu(conn, user):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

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
            message = show_my_lists(conn, user)
        elif choice == "2":
            message = show_shared_lists(conn, user)
        elif choice == "3":
            message = show_public_lists(conn, user)
        elif choice == "4":
            message = create_list(conn, user)
        else:
            message = "Please pick a number from the list."