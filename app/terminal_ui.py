import os
import subprocess


def clear_screen():
    subprocess.run(["cmd", "/c", "cls"] if os.name == "nt" else ["clear"])


def numbered_pick(rows, prompt):
    """Ask for a number from a printed list. Returns (row, message)."""
    text = input(prompt).strip()
    if not text.isdigit() or not (1 <= int(text) <= len(rows)):
        return None, "Please pick a number from the list."
    return rows[int(text) - 1], ""