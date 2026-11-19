"""The native window: the one module that imports pywebview, which is why the rest of the desktop can be tested."""

from __future__ import annotations

WIDTH = 1200
HEIGHT = 800


class NativeWindow:
    """A window of the operating system (Cocoa on macOS, WebView2 on Windows) showing one web page."""

    def show(self, url: str, title: str) -> None:
        """Open the window on *url* and return when the person closes it."""
        import webview  # noqa: PLC0415  # the optional `desktop` extra; imported only when a window opens

        webview.create_window(title, url, width=WIDTH, height=HEIGHT)
        webview.start()
