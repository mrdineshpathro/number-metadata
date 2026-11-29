"""Open one confirmed https search URL in the user's default browser.

This module is imported only after --open-web-search is explicitly requested
and confirmed. Default offline analysis and --web-links never import it.
The browser—not this process—sends the query to the search provider.
"""

from __future__ import annotations

from typing import Callable, Optional

# Tests may replace this to prove the launcher is not used for --web-links.
_opener: Optional[Callable[[str], None]] = None


def open_in_browser(url: str) -> None:
    if not url.startswith("https://"):
        raise ValueError("Only https search URLs can be opened.")
    opener = _opener
    if opener is not None:
        opener(url)
        return
    import webbrowser

    webbrowser.open(url)
