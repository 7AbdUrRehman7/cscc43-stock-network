# """Shared helper that saves a line graph as a PNG file (used by prices, predictions...)."""
import os
import shutil
import matplotlib

matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import plotext as plx

PLOT_DIR = os.environ.get("PLOT_DIR", "/data/plots")

def _writable_plot_dir():
    """Use PLOT_DIR if we can write there, otherwise a plots folder in the home folder."""
    for folder in (PLOT_DIR, os.path.join(os.path.expanduser("~"), "plots")):
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            continue
        if os.access(folder, os.W_OK):
            return folder
    return os.getcwd()


def _fmt_dates(dates):
    return [d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d) for d in dates]


def _setup_terminal_plot(title, ylabel="Close price (USD)", height=18):
    plx.clear_figure()
    plx.theme("clear")
    plx.date_form("Y-m-d")
    width = min(shutil.get_terminal_size((100, 24)).columns, 100)
    plx.plotsize(width, height)
    plx.title(title)
    plx.xlabel("Date")
    plx.ylabel(ylabel)


def save_line_chart(filename, title, x, y, ylabel="Close price (USD)", extra_lines=None):
    """Save a line chart and return the file path.
    extra_lines: optional list of (label, x, y) drawn on the same chart."""
    plot_dir = _writable_plot_dir()
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(x, y, label="Close", linewidth=1.5)
    for label, ex, ey in extra_lines or []:
        ax.plot(ex, ey, label=label, linewidth=1.5, linestyle="--")
    ax.set_title(title)
    ax.set_xlabel("Date")
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)
    if extra_lines:
        ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    path = os.path.join(plot_dir, filename)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def save_prediction_chart(
    filename,
    title,
    hist_dates,
    hist_closes,
    pred_dates,
    pred_closes,
    lower_band,
    upper_band,
):
    """Save a combined historical + forecast line chart and return the file path."""
    plot_dir = _writable_plot_dir()
    fig, ax = plt.subplots(figsize=(10, 5))

    ax.plot(hist_dates, hist_closes, label="Close", linewidth=1.5)

    bridge_dates = [hist_dates[-1]] + list(pred_dates)
    bridge_pred = [hist_closes[-1]] + list(pred_closes)
    bridge_low = [hist_closes[-1]] + list(lower_band)
    bridge_high = [hist_closes[-1]] + list(upper_band)

    ax.plot(
        bridge_dates,
        bridge_pred,
        label="Projected close",
        color="#ff7f0e",
        linestyle="--",
        linewidth=1.5,
    )
    ax.fill_between(
        bridge_dates,
        bridge_low,
        bridge_high,
        color="#ff7f0e",
        alpha=0.18,
        label="±1σ range",
    )

    ax.axvline(hist_dates[-1], color="gray", linestyle=":", linewidth=1)
    ax.set_title(title)
    ax.set_xlabel("Date")
    ax.set_ylabel("Close price (USD)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
    fig.autofmt_xdate()
    fig.tight_layout()
    path = os.path.join(plot_dir, filename)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def show_line_chart(title, x, y, ylabel="Close price (USD)", extra_lines=None):
    """Render a line chart directly in the terminal."""
    _setup_terminal_plot(title, ylabel=ylabel)
    plx.plot(_fmt_dates(x), [float(v) for v in y], label="Close", color="blue", marker="braille")
    for label, ex, ey in extra_lines or []:
        plx.plot(_fmt_dates(ex), [float(v) for v in ey], label=label, color="orange", marker="dot")
    plx.show()


def show_prediction_chart(
    title,
    hist_dates,
    hist_closes,
    pred_dates,
    pred_closes,
    lower_band,
    upper_band,
):
    """Render a combined historical + forecast chart with ±1σ bounds in the terminal."""
    _setup_terminal_plot(title)

    hist_x = _fmt_dates(hist_dates)
    hist_y = [float(v) for v in hist_closes]

    bridge_x = [hist_x[-1]] + _fmt_dates(pred_dates)
    bridge_pred = [hist_y[-1]] + [float(v) for v in pred_closes]
    bridge_low = [hist_y[-1]] + [float(v) for v in lower_band]
    bridge_high = [hist_y[-1]] + [float(v) for v in upper_band]

    plx.plot(hist_x, hist_y, label="Close", color="blue", marker="braille")
    plx.plot(bridge_x, bridge_pred, label="Projected close", color="orange", marker="braille")
    plx.plot(bridge_x, bridge_high, label="+1σ bound", color="gray", marker="dot")
    plx.plot(bridge_x, bridge_low, label="-1σ bound", color="gray", marker="dot")
    plx.show()