"""Where MASSAB keeps things.

Installed, the program and what MASSAB writes live apart, so an update can
replace the program without touching your settings or the 3 GB AI:

    %LOCALAPPDATA%\\Programs\\MASSAB    the program, replaced by each update
    %LOCALAPPDATA%\\MASSAB              settings.json, bin\\ and models\\

Run from a download or a git clone, everything stays in app\\ as before.
MASSAB_DATA in the environment picks another folder for what MASSAB writes.
"""
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)
# The installer puts this file next to the program.
INSTALLED = os.path.exists(os.path.join(APP_DIR, "installed.txt"))


def data_dir(installed=INSTALLED, environ=os.environ):
    override = environ.get("MASSAB_DATA", "").strip()
    if override:
        return override
    if installed:
        return os.path.join(environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "MASSAB")
    return APP_DIR


DATA_DIR = data_dir()
