"""The desktop app: ster in a window of its own, with the views it opens as tabs.

A front-end like the terminal editor and the command line. The tab model (:mod:`ster.desktop.tabs`) is pure;
the window, the page it draws and the process that serves the terminal UI come in later modules behind it.
"""

from __future__ import annotations
