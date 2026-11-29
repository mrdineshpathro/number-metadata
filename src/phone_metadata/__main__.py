"""Allow ``python -m phone_metadata``."""

from __future__ import annotations

from phone_metadata.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
