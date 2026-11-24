from datetime import timedelta
import numpy as np
import pandas as pd

from reqs import predict_db
import plotting
import terminal_ui

HORIZONS = {
    "1": ("1 week", 5),
    "2": ("1 month", 21),
    "3": ("3 months", 63),
    "4": ("6 months", 126),
    "5": ("1 year", 252),
}


def _ask_horizon():
    """Prompt for a future trading-day horizon. Returns (label, days, err_msg)."""
    print("\nSelect forecast horizon:")
    for key, (label, days) in HORIZONS.items():
        print(f"{key}. {label} ({days} trading days)")
    print("6. Custom number of trading days")

    choice = input("Choose: ").strip()
    if choice in HORIZONS:
        label, days = HORIZONS[choice]
        return label, days, ""

    if choice == "6":
        raw = input("Number of trading days (1 to 500): ").strip()
        if not raw.isdigit() or not (1 <= int(raw) <= 500):
            return None, None, "Please enter a whole number between 1 and 500."
        days = int(raw)
        return f"{days} trading days", days, ""

    return None, None, "Please pick a number from the list."


def _compute_forecast(df, horizon_days):
    """
    Prediction logic
    Compute Geometric Brownian Motion drift + volatility projection from historical closes.
    Returns (pred_dates, pred_closes, lower_band, upper_band).
    """
    closes = df["close"].to_numpy(dtype=float)
    log_returns = np.diff(np.log(closes))

    mu = float(np.mean(log_returns))
    sigma = float(np.std(log_returns, ddof=1)) if len(log_returns) > 1 else 0.0

    last_date = pd.Timestamp(df["date"].iloc[-1])
    last_close = closes[-1]

    steps = np.arange(1, horizon_days + 1, dtype=float)
    pred_dates = [
        d.date()
        for d in pd.bdate_range(start=last_date + timedelta(days=1), periods=horizon_days)
    ]

    expected_log_growth = mu * steps
    spread = sigma * np.sqrt(steps)

    pred_closes = last_close * np.exp(expected_log_growth)
    lower_band = last_close * np.exp(expected_log_growth - spread)
    upper_band = last_close * np.exp(expected_log_growth + spread)

    return pred_dates, pred_closes, lower_band, upper_band


def show_prediction(conn, symbol):
    """Prompt for a future interval, compute price forecast, and render summary + chart."""
    df = predict_db.get_recent_closes(conn, symbol, limit=253)
    if len(df) < 2:
        return f"Not enough historical price data to forecast '{symbol}'."

    label, horizon_days, msg = _ask_horizon()
    if horizon_days is None:
        return msg

    pred_dates, pred_closes, lower_band, upper_band = _compute_forecast(df, horizon_days)

    hist_window = df.tail(60)
    hist_dates = list(hist_window["date"])
    hist_closes = list(hist_window["close"].astype(float))

    last_date = hist_dates[-1]
    last_close = hist_closes[-1]
    end_date = pred_dates[-1]
    end_close = float(pred_closes[-1])
    pct_change = ((end_close - last_close) / last_close) * 100.0
    title = f"{symbol} Price Forecast ({label})"

    path = plotting.save_prediction_chart(
        f"{symbol}_forecast_{last_date}_{end_date}.png",
        title,
        hist_dates,
        hist_closes,
        pred_dates,
        pred_closes,
        lower_band,
        upper_band,
    )

    terminal_ui.clear_screen()
    print(f"\n=== Price Forecast: {symbol} ({label}) ===")
    print(f"Latest close ({last_date}) : {last_close:,.2f}")
    print(f"Projected    ({end_date}) : {end_close:,.2f} ({pct_change:+.2f}%)")
    print(f"±1σ Range    ({end_date}) : {lower_band[-1]:,.2f} to {upper_band[-1]:,.2f}")

    print(f"\n{'Date':<14}{'Projected':>14}{'Low (-1σ)':>14}{'High (+1σ)':>14}")
    sample_indices = np.linspace(0, horizon_days - 1, num=min(horizon_days, 8), dtype=int)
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