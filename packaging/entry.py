"""What the built desktop app runs: ster's desktop program, which is also its own child processes."""

from __future__ import annotations

import multiprocessing
import sys

from ster.desktop_app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main(sys.argv[1:])
