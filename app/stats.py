from datetime import date

from reqs import stats_db
import terminal_ui

MIN_HISTORY_DAYS = 10


def parse_date(text, default_val):
    if not text:
        return default_val, ""
    try:
        return date.fromisoformat(text), ""
    except ValueError:
        return None, "Invalid date format. Please use YYYY-MM-DD."


def ask_for_interval(conn):
    min_date, max_date = stats_db.get_date_bounds(conn)
    if min_date is None or max_date is None:
        return None, None, "", "No historical price data available."

    print(f"\nAvailable price history: {min_date} to {max_date}")
    start_raw = input(f"Start date (YYYY-MM-DD, Enter for {min_date}): ").strip()
    start_date, msg = parse_date(start_raw, min_date)
    if start_date is None:
        return None, None, "", msg

    end_raw = input(f"End date   (YYYY-MM-DD, Enter for {max_date}): ").strip()
    end_date, msg = parse_date(end_raw, max_date)
    if end_date is None:
        return None, None, "", msg

    # Deal with bad dates notices
    if start_date > end_date:
        return None, None, "", "Start date must be before end date."
    if start_date > max_date:
        return (
            None,
            None,
            "",
            f"No price data exists after {max_date} (available range: {min_date} to {max_date}).",
        )
    if end_date < min_date:
        return (
            None,
            None,
            "",
            f"No price data exists before {min_date} (available range: {min_date} to {max_date}).",
        )

    notes = []
    if start_date < min_date:
        notes.append(f"earliest available data is {min_date}")
        start_date = min_date
    if end_date > max_date:
        notes.append(f"latest available data is {max_date}")
        end_date = max_date

    if start_date >= end_date:
        return None, None, "", "Start date must be before end date."

    notice = ""
    if notes:
        notice = f"Note: {', '.join(notes).capitalize()}; showing statistics for {start_date} to {end_date}."

    return start_date, end_date, notice, ""


def validate_min_prices(conn, symbols, start_date, end_date):
    """Ensure every symbol has at least MIN_HISTORY_DAYS closing prices in [start_date, end_date]."""
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT symbol, COUNT(*)
            FROM DailyPrice
            WHERE symbol = ANY(%s) AND date BETWEEN %s AND %s
            GROUP BY symbol
            """,
            (symbols, start_date, end_date),
        )
        counts = dict(cur.fetchall())

    insufficient = [
        f"{sym} ({counts.get(sym, 0)})"
        for sym in symbols
        if counts.get(sym, 0) < MIN_HISTORY_DAYS
    ]
    if insufficient:
        return (
            f"Not enough historical prices between {start_date} and {end_date} to compute statistics "
            f"(require at least {MIN_HISTORY_DAYS} per stock: {', '.join(insufficient)})."
        )
    return ""


def format_num(val, decimals=4):
    if val is None:
        return "N/A"
    return f"{val:.{decimals}f}"


def _print_matrix(title, symbols, pair_stats, index, decimals=4):
    col_w = 12
    print(f"\n--- {title} ---")
    header = f"{'':<8}" + "".join(f"{sym:>{col_w}}" for sym in symbols)
    print(header)

    for sym_row in symbols:
        cells = []
        for sym_col in symbols:
            key = (sym_row, sym_col) if sym_row <= sym_col else (sym_col, sym_row)
            entry = pair_stats.get(key)
            val = entry[index] if entry is not None else None
            cells.append(f"{format_num(val, decimals):>{col_w}}")
        print(f"{sym_row:<8}" + "".join(cells))


def show_collection_stats(conn, title, symbols):
    """
    View for any collection of stock symbols (portfolio or stock list).
    Prompts for a date interval, computes/loads cached metrics,
    and renders COV, Beta, Covariance matrix, and Correlation matrix.
    """
    clean_symbols = sorted(set(s.strip().upper() for s in symbols if s.strip()))
    if not clean_symbols:
        return "No stocks in this collection to analyze."

    start_date, end_date, notice, msg = ask_for_interval(conn)
    if start_date is None:
        return msg

    err = validate_min_prices(conn, clean_symbols, start_date, end_date)
    if err:
        return err

    while True:
        single_stats, pair_stats = stats_db.get_collection_statistics(
            conn, clean_symbols, start_date, end_date
        )

        terminal_ui.clear_screen()
        print(f"\n=== Statistics: {title} ===")
        print(f"Interval : {start_date} to {end_date}")
        if notice:
            print(notice)

        print(f"\n{'Symbol':<10}{'COV':>12}{'Beta':>12}{'Days':>8}")
        for sym in clean_symbols:
            cov, beta, days = single_stats.get(sym, (None, None, 0))
            print(f"{sym:<10}{format_num(cov):>12}{format_num(beta):>12}{days:>8}")

        _print_matrix("Covariance Matrix (Daily Returns)", clean_symbols, pair_stats, index=0, decimals=6)
        _print_matrix("Correlation Matrix (Daily Returns)", clean_symbols, pair_stats, index=1, decimals=4)

        print("\n1. Change date interval")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return ""
        elif choice == "1":
            new_start, new_end, new_notice, msg = ask_for_interval(conn)
            if new_start is None:
                return msg
            err = validate_min_prices(conn, clean_symbols, new_start, new_end)
            if err:
                return err
            start_date, end_date, notice = new_start, new_end, new_notice
        else:
            return "Please pick a number from the list."


def _analyze_custom_symbols(conn):
    terminal_ui.clear_screen()
    print("\n=== Analyze Custom Stocks ===")
    raw = input("Enter stock symbols separated by commas (e.g. AAPL, MSFT, GOOGL): ").strip()
    if not raw:
        return ""

    requested = [s.strip().upper() for s in raw.split(",") if s.strip()]
    valid_symbols = stats_db.filter_existing_symbols(conn, requested)
    if not valid_symbols:
        return "None of those stock symbols were found."

    missing = set(requested) - set(valid_symbols)
    if missing:
        print(f"Skipping unknown symbols: {', '.join(sorted(missing))}")

    return show_collection_stats(conn, ", ".join(valid_symbols), valid_symbols)


def menu(conn, user):
    message = ""
    while True:
        terminal_ui.clear_screen()
        if message:
            print(f"\n{message}")
            message = ""

        print("\n=== Stock Statistics ===")
        print("1. Analyze a custom set of stocks")
        print("0. Back")
        choice = input("Choose: ").strip()

        if choice == "0":
            return
        elif choice == "1":
            message = _analyze_custom_symbols(conn)
        else:
            message = "Please pick a number from the list."