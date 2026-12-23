"""Locate the Tcl/Tk scripts installed with the Windows base interpreter."""
import os
from pathlib import Path
import sys
import tkinter as tk


def create_root():
    # A Windows venv can import _tkinter yet miss the base install's scripts.
    # Use only the current interpreter's versioned directories, process-locally.
    if sys.platform == "win32":
        base = Path(sys.base_prefix) / "tcl"
        for key, folder, script in (
            ("TCL_LIBRARY", f"tcl{tk.TclVersion}", "init.tcl"),
            ("TK_LIBRARY", f"tk{tk.TkVersion}", "tk.tcl"),
        ):
            directory = base / folder
            if (directory / script).is_file():
                os.environ[key] = str(directory)
    return tk.Tk()


if __name__ == "__main__":
    try:
        root = create_root()
        root.withdraw()
        print("Tcl/Tk startup passed:", root.tk.call("info", "patchlevel"))
        root.destroy()
    except tk.TclError as exc:
        raise SystemExit(f"Could not initialize Tcl/Tk. Check Python's Tcl/Tk installation.\n{exc}")
