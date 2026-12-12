"""Enable ``python -m region_scanner``."""

from __future__ import annotations

import sys

from region_scanner.cli import main

if __name__ == "__main__":
    sys.exit(main())
