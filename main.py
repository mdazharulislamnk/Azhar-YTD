"""Entry point for Azhar YouTube Video Downloader."""

from __future__ import annotations

import ctypes
import sys


def _set_windows_app_id() -> None:
    """Assign a dedicated Windows AppUserModelID so the taskbar shows our custom icon."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Azhar.YouTubeVideoDownloader.2.0"
            )
        except Exception:
            pass


def main() -> None:
    _set_windows_app_id()
    from app.ui import AzharYTDApp

    app = AzharYTDApp()
    app.mainloop()


if __name__ == "__main__":
    main()
