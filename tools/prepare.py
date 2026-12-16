# SPDX-License-Identifier: GPL-3.0-only
"""Double-click or drag a local backup onto prepare.cmd on Windows."""

import sys
from pathlib import Path

if sys.version_info < (3, 12):
    raise SystemExit("Python 3.12+ required")

from casiowin_zh.manager import main

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    if len(sys.argv) == 1:
        from tkinter import Tk, filedialog

        window = Tk()
        window.withdraw()
        filename = filedialog.askopenfilename(
            title="CASIOWIN-ZH", filetypes=[("ROM", "*.bin *.rom"), ("All", "*")]
        )
        window.destroy()
        if not filename:
            raise SystemExit(0)
        sys.argv.extend([filename, "--output", str(root / "CASIOWIN-ZH")])
    sys.argv.extend(["--managers", str(root / "managers")])
    raise SystemExit(main())
