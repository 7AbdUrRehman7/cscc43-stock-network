from datetime import date

from reqs import stats_db
import terminal_ui


def _parse_date(text, default_val):
    if not text:
        return default_val, ""
    try:
        return date.fromisoformat(text), ""
    except ValueError:
        return None, "Invalid date format. Please use YYYY-MM-DD."


def _ask_interval(conn):
    min_date, max_date = stats_db.get_date_bounds(conn)
    if min_date is None or max_date is None:
        return None, None, "No historical price data available."

    print(f"\nAvailable price history: {min_date} to {max_date}")
    start_raw = input(f"Start date (YYYY-MM-DD, Enter for {min_date}): ").strip()
    start_date, msg = _parse_date(start_raw, min_date)
    if start_date is None:
        return None, None, msg

    end_raw = input(f"End date   (YYYY-MM-DD, Enter for {max_date}): ").strip()
    end_date, msg = _parse_date(end_raw, max_date)
    if end_date is None:
        return None, None, msg

    if start_date > end_date:
        return None, None, "Start date must be on or before end date."

    return start_date, end_date, ""


def _fmt_num(val, decimals=4):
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
            cells.append(f"{_fmt_num(val, decimals):>{col_w}}")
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

    start_date, end_date, msg = _ask_interval(conn)
    if start_date is None:
        return msg

    while True:
        single_stats, pair_stats = stats_db.get_collection_statistics(
            conn, clean_symbols, start_date, end_date
        )

        terminal_ui.clear_screen()
        print(f"\n=== Statistics: {title} ===")
        print(f"Interval : {start_date} to {end_date}")

        print(f"\n{'Symbol':<10}{'COV':>12}{'Beta':>12}{'Days':>8}")
        for sym in clean_symbols:
            cov, beta, days = single_stats.get(sym, (None, None, 0))
            print(f"{sym:<10}{_fmt_num(cov):>12}{_fmt_num(beta):>12}{days:>8}")

        _print_matrix("Covariance Matrix (Daily Returns)", clean_symbols, pair_stats, index=0, decimals=6)
        _print_matrix("Correlation Matrix (Daily Returns)", clean_symbols, pair_stats, index=1, decimals=4)

        print("\n1. Change date interval")
        print("0. Back")
        choice = input("Choose: ").strip()
        if choice == "0":
            return ""
        elif choice == "1":
            new_start, new_end, msg = _ask_interval(conn)
            if new_start is None:
                return msg
            start_date, end_date = new_start, new_end
        else:
            return "Please pick a number from the list."


def _analyze_custom_symbols(conn):
    raw = input("\nEnter stock symbols separated by commas (e.g. AAPL, MSFT, GOOGL): ").strip()
    if not raw:
        return "Cancelled."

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