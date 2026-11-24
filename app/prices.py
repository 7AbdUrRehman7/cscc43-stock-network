"""Stock prices: add new daily prices, see history as a table and a graph (Abd).

Old prices (the CSV) and new prices (added here) live in the same table,
DailyPrice, so every view already shows both together.
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import cache
import plotting
import terminal_ui

# Menu choice -> (label, SQL interval). Counted back from the stock's latest date.
INTERVALS = {
    "1": ("1 week", "1 week"),
    "2": ("1 month", "1 month"),
    "3": ("3 months", "3 months"),
    "4": ("1 year", "1 year"),
    "5": ("5 years", "5 years"),
}


def ask_price(label):
    try:
        value = Decimal(input(f"{label}: ").strip())
    except InvalidOperation:
        return None, "Please enter a number, like 150.25."
    if value <= 0:
        return None, "The price must be more than 0."
    return value, ""


def ask_date(label):
    text = input(f"{label} (YYYY-MM-DD): ").strip()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date(), ""
    except ValueError:
        return None, "Please use the format YYYY-MM-DD, like 2018-02-08."


# ---------- search ----------
def search_stock(conn):
    text = input("Part of a symbol or company name: ").strip()
    if not text:
        return ""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT s.symbol, s.company_name, MIN(d.date), MAX(d.date)
            FROM Stock s LEFT JOIN DailyPrice d ON d.symbol = s.symbol
            WHERE s.symbol ILIKE %s OR s.company_name ILIKE %s
            GROUP BY s.symbol, s.company_name
            ORDER BY s.symbol LIMIT 20
            """,
            (f"%{text}%", f"%{text}%"),
        )
        rows = cur.fetchall()
    if not rows:
        return "No stock found."
    terminal_ui.clear_screen()
    print(f"\n{'Symbol':<8}{'Company':<30}{'First day':<12}{'Last day':<12}")
    for sym, name, first, last in rows:
        print(f"{sym:<8}{name:<30}{str(first):<12}{str(last):<12}")
    input("\nPress Enter to go back...")
    return ""


# ---------- add a new daily price ----------
def add_price(conn):
    symbol = input("Stock symbol: ").strip().upper()
    if not symbol:
        return ""
    day, msg = ask_date("Date")
    if day is None:
        return msg
    if day > date.today():
        return "That date is in the future."
    prices_in = []
    for label in ("Open", "High", "Low", "Close"):
        val, msg = ask_price(label)
        if val is None:
            return msg
        prices_in.append(val)
    open_, high, low, close = prices_in
    vol_text = input("Volume (number of shares traded): ").strip()
    if not vol_text.isdigit():
        return "Volume must be a whole number, 0 or more."
    volume = int(vol_text)
    if not (low <= open_ <= high and low <= close <= high):
        return "Open and close must be between low and high."

    with conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM Stock WHERE symbol = %s", (symbol,))
        if cur.fetchone() is None:
            answer = input(f"'{symbol}' is not in the system. Add it as a new stock? (y/n): ")
            if answer.strip().lower() != "y":
                return ""
            name = input("Company name: ").strip() or symbol
            cur.execute("INSERT INTO Stock (symbol, company_name) VALUES (%s, %s)", (symbol, name))
        cur.execute(
            "INSERT INTO DailyPrice (symbol, date, open, high, low, close, volume) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING date",
            (symbol, day, open_, high, low, close, volume),
        )
        added = cur.fetchone() is not None
    if added:
        print(f"Saved the price for {symbol} on {day}.")
        print("Updating the saved statistics (a few seconds)...")
        cache.refresh_returns(conn)
        return f"Saved the price for {symbol} on {day}."
    else:
        return f"{symbol} already has a price for {day}. Only one price per stock per day."


# ---------- history: table + graph ----------
def pick_range(conn, symbol):
    """Return (start, end, msg) dates."""
    with conn, conn.cursor() as cur:
        cur.execute("SELECT MIN(date), MAX(date) FROM DailyPrice WHERE symbol = %s", (symbol,))
        first, last = cur.fetchone()
    if first is None:
        return None, None, f"No prices found for '{symbol}'."
    print(f"\n{symbol} has prices from {first} to {last}.")
    print("Time range, counted back from the last day:")
    for key, (label, _) in INTERVALS.items():
        print(f"{key}. Last {label}")
    print("6. Choose my own dates\n7. Everything")
    choice = input("Choose: ").strip()
    if choice in INTERVALS:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT %s::date - %s::interval", (last, INTERVALS[choice][1]))
            start = cur.fetchone()[0].date()
        return start, last, ""
    if choice == "6":
        start, msg = ask_date("From")
        if start is None:
            return None, None, msg
        end, msg = ask_date("To")
        if end is None:
            return None, None, msg
        if start > end:
            return None, None, "The start date must be before the end date."
        return start, end, ""
    if choice == "7":
        return first, last, ""
    return None, None, "Please pick a number from the list."


def show_history(conn, symbol=None):
    from_menu = symbol is None
    if from_menu:
        symbol = input("Stock symbol: ").strip().upper()
    if not symbol:
        return ""
    start, end, msg = pick_range(conn, symbol)
    if start is None:
        if from_menu:
            return msg
        print(msg)
        return ""
    with conn, conn.cursor() as cur:
        cur.execute(
            "SELECT date, open, high, low, close, volume FROM DailyPrice "
            "WHERE symbol = %s AND date BETWEEN %s AND %s ORDER BY date",
            (symbol, start, end),
        )
        rows = cur.fetchall()
    if not rows:
        msg = "No prices in that time range."
        if from_menu:
            return msg
        print(msg)
        return ""

    terminal_ui.clear_screen()
    print(f"\n{symbol} prices, {rows[0][0]} to {rows[-1][0]} ({len(rows)} days)")
    print(f"{'Date':<12}{'Open':>10}{'High':>10}{'Low':>10}{'Close':>10}{'Volume':>14}")

    def line(r):
        d, o, h, l, c, v = r
        print(f"{str(d):<12}{o:>10,.2f}{h:>10,.2f}{l:>10,.2f}{c:>10,.2f}{v:>14,}")

    if len(rows) <= 30:
        for r in rows:
            line(r)
    else:  # long range: show the start and end, the graph shows the rest
        for r in rows[:10]:
            line(r)
        print(f"{'...':<12}({len(rows) - 20} more days, see the graph)")
        for r in rows[-10:]:
            line(r)

    closes = [r[4] for r in rows]
    dates = [r[0] for r in rows]
    float_closes = [float(c) for c in closes]
    title = f"{symbol} close price, {rows[0][0]} to {rows[-1][0]}"

    print(f"\nLowest close: {min(closes):,.2f}   Highest close: {max(closes):,.2f}\n")
    plotting.show_line_chart(title, dates, float_closes)

    path = plotting.save_line_chart(
        f"{symbol}_{rows[0][0]}_{rows[-1][0]}.png",
        title,
        dates,
        float_closes,
    )
    print(f"\nGraph saved: {path}  (open it in VS Code)")
    
    if from_menu:
        input("\nPress Enter to go back...")
    return ""


# ---------- menu ----------
def menu(conn, user):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print("\n=== Stock prices ===")
        print("1. See price history (table and graph)")
        print("2. Add a new daily price")
        print("3. Search for a stock")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        elif choice == "1":
            message = show_history(conn)
        elif choice == "2":
            message = add_price(conn)
        elif choice == "3":
            message = search_stock(conn)
        else:
            message = "Please pick a number from the list."