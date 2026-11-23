import os
import subprocess


def clear_screen():
    subprocess.run(["cmd", "/c", "cls"] if os.name == "nt" else ["clear"])