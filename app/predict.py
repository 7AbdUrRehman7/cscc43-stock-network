from datetime import date, timedelta
import numpy as np
import pandas as pd

from reqs import predict_db
import plotting
import terminal_ui

MIN_HISTORY_DAYS = 10
MAX_FORECAST_DAYS = 365


def ask_dates(first_date, last_date):
    """Prompt for data cutoff date and target end date. Returns (start_date, end_date, err_msg)."""
    print(f"\nAvailable historical data: {first_date} to {last_date}")
    dates = []
    for label in ("Start / data cutoff", "End / target"):
        raw = input(f"{label} date (YYYY-MM-DD): ").strip()
        if not raw:
            return None, None, ""
        try:
            dates.append(date.fromisoformat(raw))
        except ValueError:
            return None, None, "Please enter a valid date in YYYY-MM-DD format"

    start_date, end_date = dates
    if start_date >= end_date:
        return None, None, "The start date must be before the end date."

    return start_date, end_date, ""


def _show_existing_data(symbol, start_date, end_date, latest_db_date, df):
    """Display actual historical prices if requested range lines within data"""
    dates = list(df["date"])
    closes = [float(c) for c in df["close"]]

    actual_start = dates[0]
    actual_end = dates[-1]
    start_close = closes[0]
    end_close = closes[-1]
    pct_change = ((end_close - start_close) / start_close) * 100.0
    title = f"{symbol} Actual Close Price ({actual_start} to {actual_end})"

    path = plotting.save_line_chart(
        f"{symbol}_actual_{actual_start}_{actual_end}.png",
        title,
        dates,
        closes,
    )

    terminal_ui.clear_screen()
    print(f"\n=== Historical Price Data: {symbol} ({start_date} to {end_date}) ===")
    print(
        f"Note: Historical data for {symbol} already exists through {latest_db_date}. "
        "Displaying actual recorded prices instead of a prediction."
    )
    print(f"\nStart close  ({actual_start}) : {start_close:,.2f}")
    print(f"End close    ({actual_end}) : {end_close:,.2f} ({pct_change:+.2f}%)")
    print(f"Lowest close              : {min(closes):,.2f}")
    print(f"Highest close             : {max(closes):,.2f}")

    print()
    plotting.show_line_chart(title, dates, closes)
    print(f"\nGraph saved: {path}")

    input("\nPress Enter to go back...")
    return ""


def compute_forecast(df, end_date):
    """
    Compute Geometric Brownian Motion drift + volatility projection from historical closes
    """
    closes = df["close"].to_numpy(dtype=float)
    log_returns = np.diff(np.log(closes))

    mu = float(np.mean(log_returns))
    sigma = float(np.std(log_returns, ddof=1)) if len(log_returns) > 1 else 0.0

    last_date = pd.Timestamp(df["date"].iloc[-1])
    last_close = closes[-1]

    b_dates = pd.bdate_range(start=last_date + timedelta(days=1), end=pd.Timestamp(end_date))
    pred_dates = [d.date() for d in b_dates]
    if not pred_dates:
        return [], np.array([]), np.array([]), np.array([])

    steps = np.arange(1, len(pred_dates) + 1, dtype=float)
    expected_log_growth = mu * steps
    spread = sigma * np.sqrt(steps)

    pred_closes = last_close * np.exp(expected_log_growth)
    lower_band = last_close * np.exp(expected_log_growth - spread)
    upper_band = last_close * np.exp(expected_log_growth + spread)

    return pred_dates, pred_closes, lower_band, upper_band


def show_prediction(conn, symbol):
    """Prompt for cutoff and target dates, then show actual data or compute a forecast."""
    first_date, last_date = predict_db.get_date_bounds(conn, symbol)
    if first_date is None:
        return f"No historical price data found for '{symbol}'."

    start_date, end_date, msg = ask_dates(first_date, last_date)
    if start_date is None:
        return msg

    # Show actual data if end date lies before our available data
    if end_date <= last_date:
        if end_date < first_date:
            return f"No price data exists on or before {end_date} (earliest available: {first_date})."

        actual_df = predict_db.get_closes_between(conn, symbol, start_date, end_date)
        if actual_df.empty:
            return f"No recorded trading data for '{symbol}' between {start_date} and {end_date}."

        return _show_existing_data(symbol, start_date, end_date, last_date, actual_df)

    # Start date must be within given data dates
    if start_date > last_date:
        return f"Cutoff date {start_date} cannot be after the latest available data ({last_date})."

    # Max prediction cutoff of 1y
    if (end_date - start_date).days > MAX_FORECAST_DAYS:
        return f"Forecasts are limited to {MAX_FORECAST_DAYS} days from the cutoff date."

    # Max data points before prediction
    df = predict_db.get_closes_up_to(conn, symbol, start_date, limit=253)
    if len(df) < MIN_HISTORY_DAYS:
        return (
            f"Not enough historical prices on or before {start_date} to forecast '{symbol}' "
            f"(found {len(df)}, require at least {MIN_HISTORY_DAYS})."
        )

    pred_dates, pred_closes, lower_band, upper_band = compute_forecast(df, end_date)
    if not pred_dates:
        return "No trading days fall between the cutoff date and the end date."

    hist_window = df.tail(60)
    hist_dates = list(hist_window["date"])
    hist_closes = list(hist_window["close"].astype(float))

    cutoff_actual_date = hist_dates[-1]
    cutoff_close = hist_closes[-1]
    final_pred_date = pred_dates[-1]
    final_pred_close = float(pred_closes[-1])
    pct_change = ((final_pred_close - cutoff_close) / cutoff_close) * 100.0
    title = f"{symbol} Price Forecast ({cutoff_actual_date} to {final_pred_date})"

    path = plotting.save_prediction_chart(
        f"{symbol}_forecast_{cutoff_actual_date}_{final_pred_date}.png",
        title,
        hist_dates,
        hist_closes,
        pred_dates,
        pred_closes,
        lower_band,
        upper_band,
    )

    terminal_ui.clear_screen()
    print(f"\n=== Price Forecast: {symbol} (Cutoff: {start_date} -> Target: {end_date}) ===")
    print(f"Cutoff close ({cutoff_actual_date}) : {cutoff_close:,.2f}")
    print(f"Projected    ({final_pred_date}) : {final_pred_close:,.2f} ({pct_change:+.2f}%)")
    print(f"±1σ Range    ({final_pred_date}) : {lower_band[-1]:,.2f} to {upper_band[-1]:,.2f}")

    print(f"\n{'Date':<14}{'Projected':>14}{'Low (-1σ)':>14}{'High (+1σ)':>14}")
    sample_indices = np.linspace(0, len(pred_dates) - 1, num=min(len(pred_dates), 8), dtype=int)
    for idx in dict.fromkeys(sample_indices):
        print(
            f"{str(pred_dates[idx]):<14}"
            f"{pred_closes[idx]:>14,.2f}"
            f"{lower_band[idx]:>14,.2f}"
            f"{upper_band[idx]:>14,.2f}"
        )

    print()
    plotting.show_prediction_chart(
        title,
        hist_dates,
        hist_closes,
        pred_dates,
        pred_closes,
        lower_band,
        upper_band,
    )
    print(f"\nGraph saved: {path}")
    
    input("\nPress Enter to go back...")
    return ""