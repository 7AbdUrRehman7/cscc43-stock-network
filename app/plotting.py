"""Shared helper that saves a line graph as a PNG file (used by prices, predictions...)."""
import os
import matplotlib

matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt

PLOT_DIR = os.environ.get("PLOT_DIR", "/data/plots")


def save_line_chart(filename, title, x, y, ylabel="Close price (USD)", extra_lines=None):
    """Save a line chart and return the file path.
    extra_lines: optional list of (label, x, y) drawn on the same chart."""
    os.makedirs(PLOT_DIR, exist_ok=True)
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
    path = os.path.join(PLOT_DIR, filename)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
