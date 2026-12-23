import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import tk_runtime


def test_base_interpreter_scripts_selected_before_window_creation():
    with TemporaryDirectory() as tmp, patch.dict(os.environ), patch.object(sys, "base_prefix", tmp):
        base = Path(tmp) / "tcl"
        tcl = base / f"tcl{tk_runtime.tk.TclVersion}"
        tk = base / f"tk{tk_runtime.tk.TkVersion}"
        tcl.mkdir(parents=True)
        tk.mkdir()
        (tcl / "init.tcl").touch()
        (tk / "tk.tcl").touch()

        def check_paths():
            assert os.environ["TCL_LIBRARY"] == str(tcl)
            assert os.environ["TK_LIBRARY"] == str(tk)

        with patch.object(sys, "platform", "win32"), patch.object(tk_runtime.tk, "Tk", check_paths):
            tk_runtime.create_root()


def test_missing_scripts_preserve_custom_installation():
    with TemporaryDirectory() as tmp, patch.dict(os.environ, TCL_LIBRARY="custom", TK_LIBRARY="other"):
        with patch.object(sys, "base_prefix", tmp), patch.object(sys, "platform", "win32"), \
                patch.object(tk_runtime.tk, "Tk") as root:
            tk_runtime.create_root()
            root.assert_called_once()
            assert os.environ["TCL_LIBRARY"] == "custom"
            assert os.environ["TK_LIBRARY"] == "other"
