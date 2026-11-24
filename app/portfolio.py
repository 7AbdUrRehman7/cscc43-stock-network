"""Portfolios: cash, buy and sell (Abd)."""
from decimal import Decimal, InvalidOperation

import predict
import prices
import stats
import terminal_ui

MONEY = Decimal("0.01")


# ---------- small input helpers ----------
def ask_money(prompt):
    try:
        value = Decimal(input(prompt).strip()).quantize(MONEY)
    except InvalidOperation:
        return None, "Please enter a number, like 100 or 25.50."
    if value <= 0:
        return None, "The amount must be more than 0."
    return value, ""


def ask_shares(prompt):
    text = input(prompt).strip()
    if not text.isdigit() or int(text) <= 0:
        return None, "Please enter a whole number of shares, more than 0."
    return int(text), ""


def ask_portfolio_id(conn, user, prompt="Portfolio number (or Enter to go back): "):
    """Ask for a portfolio id and make sure it belongs to this user."""
    text = input(prompt).strip()
    if not text:
        return None, ""
    if not text.isdigit():
        return None, "Please enter the portfolio number."
    
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT portfolio_id FROM Portfolio WHERE portfolio_id = %s AND user_id = %s",
            (int(text), user["user_id"]),
        )
        if cur.fetchone() is None:
            return None, "You don't have a portfolio with that number."
        
    return int(text), ""


# ---------- queries ----------
# Current price of a stock = its most recent close price we have.
LATEST_CLOSE_SQL = (
    "SELECT close FROM DailyPrice WHERE symbol = %s ORDER BY date DESC LIMIT 1"
)


def list_portfolios(conn, user):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT p.portfolio_id, p.name, p.cash_balance,
                   COALESCE(SUM(h.shares * lp.close), 0) AS stock_value
            FROM Portfolio p
            LEFT JOIN Holds h ON h.portfolio_id = p.portfolio_id
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = h.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE p.user_id = %s
            GROUP BY p.portfolio_id, p.name, p.cash_balance
            ORDER BY p.portfolio_id
            """,
            (user["user_id"],),
        )
        rows = cur.fetchall()
    if not rows:
        print("\nYou have no portfolios yet.")
        return False
    print(f"\n{'No.':<5}{'Name':<25}{'Cash':>14}{'Stocks':>14}{'Total':>14}")
    for pid, name, cash, stock in rows:
        print(f"{pid:<5}{name:<25}{cash:>14,.2f}{stock:>14,.2f}{cash + stock:>14,.2f}")
    return True


def create_portfolio(conn, user):
    name = input("Portfolio name: ").strip()
    if not name:
        return "The name can't be empty."
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO Portfolio (name, user_id) VALUES (%s, %s) RETURNING portfolio_id",
            (name, user["user_id"]),
        )
        pid = cur.fetchone()[0]
    return f"Portfolio '{name}' created (number {pid})."


def view_portfolio(conn, pid):
    with conn, conn.cursor() as cur:
        cur.execute("SELECT name, cash_balance FROM Portfolio WHERE portfolio_id = %s", (pid,))
        name, cash = cur.fetchone()
        cur.execute(
            """
            SELECT h.symbol, s.company_name, h.shares, lp.close, h.shares * lp.close
            FROM Holds h
            JOIN Stock s ON s.symbol = h.symbol
            LEFT JOIN LATERAL (
                SELECT close FROM DailyPrice d
                WHERE d.symbol = h.symbol ORDER BY date DESC LIMIT 1
            ) lp ON TRUE
            WHERE h.portfolio_id = %s
            ORDER BY h.symbol
            """,
            (pid,),
        )
        holdings = cur.fetchall()
    print(f"\n=== {name} ===")
    print(f"Cash: {cash:,.2f}")
    total_stock = Decimal(0)
    if holdings:
        print(f"\n{'Symbol':<8}{'Shares':>8}{'Last close':>14}{'Value':>16}")
        for sym, _company, shares, price, value in holdings:
            value = value or Decimal(0)
            total_stock += value
            print(f"{sym:<8}{shares:>8}{(price or 0):>14,.2f}{value:>16,.2f}")
    else:
        print("No stocks held.")
    print(f"\nStocks value: {total_stock:,.2f}")
    print(f"Total value (cash + stocks): {cash + total_stock:,.2f}")


def show_transactions(conn, pid):
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT timestamp, type, amount, shares, symbol
            FROM Transaction WHERE portfolio_id = %s
            ORDER BY txn_id DESC LIMIT 15
            """,
            (pid,),
        )
        rows = cur.fetchall()
    if not rows:
        return "No transactions yet."
    terminal_ui.clear_screen()
    print(f"\n{'When':<20}{'Type':<10}{'Amount':>12}{'Shares':>8}  Symbol")
    for ts, typ, amount, shares, sym in rows:
        print(f"{ts:%Y-%m-%d %H:%M:%S}  {typ:<10}{amount:>10,.2f}{(shares or ''):>8}  {sym or ''}")
    input("\nPress Enter to go back...")
    return ""


# ---------- money moves ----------
def deposit(conn, pid):
    amount, msg = ask_money("Amount to deposit: ")
    if amount is None:
        return msg
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance + %s WHERE portfolio_id = %s",
            (amount, pid),
        )
        cur.execute(
            "INSERT INTO Transaction (type, amount, portfolio_id) VALUES ('deposit', %s, %s)",
            (amount, pid),
        )
    return f"Deposited {amount:,.2f}."


def withdraw(conn, pid):
    amount, msg = ask_money("Amount to withdraw: ")
    if amount is None:
        return msg
    with conn, conn.cursor() as cur:
        # Only subtracts if there is enough cash.
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance - %s "
            "WHERE portfolio_id = %s AND cash_balance >= %s RETURNING cash_balance",
            (amount, pid, amount),
        )
        if cur.fetchone() is None:
            return "Not enough cash."
        cur.execute(
            "INSERT INTO Transaction (type, amount, portfolio_id) VALUES ('withdraw', %s, %s)",
            (amount, pid),
        )
    return f"Withdrew {amount:,.2f}."


def transfer(conn, user, from_pid):
    to_pid, msg = ask_portfolio_id(conn, user, "Move cash TO portfolio number: ")
    if to_pid is None:
        return msg
    if to_pid == from_pid:
        return "Pick a different portfolio."
    amount, msg = ask_money("Amount to move: ")
    if amount is None:
        return msg
    with conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance - %s "
            "WHERE portfolio_id = %s AND cash_balance >= %s RETURNING cash_balance",
            (amount, from_pid, amount),
        )
        if cur.fetchone() is None:
            return "Not enough cash."
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance + %s WHERE portfolio_id = %s",
            (amount, to_pid),
        )
        # A move is saved as a withdrawal from one and a deposit into the other.
        cur.execute(
            "INSERT INTO Transaction (type, amount, portfolio_id) VALUES ('withdraw', %s, %s)",
            (amount, from_pid),
        )
        cur.execute(
            "INSERT INTO Transaction (type, amount, portfolio_id) VALUES ('deposit', %s, %s)",
            (amount, to_pid),
        )
    return f"Moved {amount:,.2f} to portfolio {to_pid}."


# ---------- buy and sell ----------
def buy(conn, pid):
    symbol = input("Stock symbol (like AAPL): ").strip().upper()
    shares, msg = ask_shares("Number of shares to buy: ")
    if not symbol or shares is None:
        return msg
    with conn, conn.cursor() as cur:
        cur.execute(LATEST_CLOSE_SQL, (symbol,))
        row = cur.fetchone()
        if row is None:
            return f"No price data for '{symbol}'."
        price = row[0]
        cost = (price * shares).quantize(MONEY)
        # Same safe pattern: subtract only if there is enough cash.
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance - %s "
            "WHERE portfolio_id = %s AND cash_balance >= %s RETURNING cash_balance",
            (cost, pid, cost),
        )
        if cur.fetchone() is None:
            return f"Not enough cash. {shares} x {symbol} at {price:,.2f} costs {cost:,.2f}."
        cur.execute(
            "INSERT INTO Holds (portfolio_id, symbol, shares) VALUES (%s, %s, %s) "
            "ON CONFLICT (portfolio_id, symbol) DO UPDATE SET shares = Holds.shares + EXCLUDED.shares",
            (pid, symbol, shares),
        )
        cur.execute(
            "INSERT INTO Transaction (type, amount, shares, portfolio_id, symbol) "
            "VALUES ('buy', %s, %s, %s, %s)",
            (cost, shares, pid, symbol),
        )
    return f"Bought {shares} x {symbol} at {price:,.2f} for {cost:,.2f}."


def sell(conn, pid):
    symbol = input("Stock symbol to sell: ").strip().upper()
    shares, msg = ask_shares("Number of shares to sell: ")
    if not symbol or shares is None:
        return msg
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT shares FROM Holds WHERE portfolio_id = %s AND symbol = %s FOR UPDATE",
            (pid, symbol),
        )
        row = cur.fetchone()
        if row is None or row[0] < shares:
            return f"You don't own {shares} shares of {symbol}."
        cur.execute(LATEST_CLOSE_SQL, (symbol,))
        price = cur.fetchone()[0]
        income = (price * shares).quantize(MONEY)
        if row[0] == shares:
            cur.execute(
                "DELETE FROM Holds WHERE portfolio_id = %s AND symbol = %s", (pid, symbol)
            )
        else:
            cur.execute(
                "UPDATE Holds SET shares = shares - %s WHERE portfolio_id = %s AND symbol = %s",
                (shares, pid, symbol),
            )
        cur.execute(
            "UPDATE Portfolio SET cash_balance = cash_balance + %s WHERE portfolio_id = %s",
            (income, pid),
        )
        cur.execute(
            "INSERT INTO Transaction (type, amount, shares, portfolio_id, symbol) "
            "VALUES ('sell', %s, %s, %s, %s)",
            (income, shares, pid, symbol),
        )
    return f"Sold {shares} x {symbol} at {price:,.2f} for {income:,.2f}."


def holding_history(conn, pid):
    """Pick one of the stocks in this portfolio and show its price history."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT symbol FROM Holds WHERE portfolio_id = %s ORDER BY symbol", (pid,))
        symbols = [r[0] for r in cur.fetchall()]
    if not symbols:
        return "No stocks held yet."

    terminal_ui.clear_screen()
    print("\nStocks in this portfolio: " + ", ".join(symbols))
    symbol = input("Choose a stock to view: ").strip().upper()
    if not symbol:
        return ""
    if symbol not in symbols:
        return "That stock is not in this portfolio."

    terminal_ui.clear_screen()
    prices.show_history(conn, symbol)
    input("\nPress Enter to go back...")
    return ""


def portfolio_statistics(conn, pid):
    """Display COV, Beta, covariance, and correlation matrices for stocks in this portfolio."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT name FROM Portfolio WHERE portfolio_id = %s", (pid,))
        row = cur.fetchone()
        if row is None:
            return "Portfolio not found."

        name = row[0]
        cur.execute("SELECT symbol FROM Holds WHERE portfolio_id = %s ORDER BY symbol", (pid,))
        symbols = [r[0] for r in cur.fetchall()]

    terminal_ui.clear_screen()
    return stats.show_collection_stats(conn, name, symbols)


def portfolio_prediction(conn, pid):
    """Pick one of the stocks in this portfolio and show its future price forecast."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT symbol FROM Holds WHERE portfolio_id = %s ORDER BY symbol", (pid,))
        symbols = [r[0] for r in cur.fetchall()]
    if not symbols:
        return "No stocks held yet."

    terminal_ui.clear_screen()
    print("\nStocks in this portfolio: " + ", ".join(symbols))
    symbol = input("Which stock? ").strip().upper()
    if not symbol:
        return ""

    if symbol not in symbols:
        return "That stock is not in this portfolio."
    return predict.show_prediction(conn, symbol)


# ---------- menus ----------
def portfolio_menu(conn, user, pid):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        view_portfolio(conn, pid)
        print("\n1. Deposit cash")
        print("2. Withdraw cash")
        print("3. Transfer cash between portfolios")
        print("4. Buy stock")
        print("5. Sell stock")
        print("6. Recent transactions")
        print("7. Price history")
        print("8. Portfolio statistics")
        print("9. Stock Predictions")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            message = deposit(conn, pid)
        elif choice == "2":
            message = withdraw(conn, pid)
        elif choice == "3":
            message = transfer(conn, user, pid)
        elif choice == "4":
            message = buy(conn, pid)
        elif choice == "5":
            message = sell(conn, pid)
        elif choice == "6":
            message = show_transactions(conn, pid)
        elif choice == "7":
            message = holding_history(conn, pid)
        elif choice == "8":
            message = portfolio_statistics(conn, pid)
        elif choice == "9":
            message = portfolio_prediction(conn, pid)
        else:
            message = "Please pick a number from the list."


def menu(conn, user):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print("\n=== My portfolios ===")
        print("1. See my portfolios")
        print("2. Create a portfolio")
        print("3. Open a portfolio")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            terminal_ui.clear_screen()
            if list_portfolios(conn, user):
                input("\nPress Enter to go back...")
            else:
                message = "You have no portfolios yet."
        elif choice == "2":
            message = create_portfolio(conn, user)
        elif choice == "3":
            terminal_ui.clear_screen()
            if list_portfolios(conn, user):
                pid, message = ask_portfolio_id(conn, user)
                if pid is not None:
                    portfolio_menu(conn, user, pid)
            else:
                message = "You have no portfolios yet."
        else:
            message = "Please pick a number from the list."