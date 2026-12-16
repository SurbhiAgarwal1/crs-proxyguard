"""Allow running crs-proxyguard via `python -m crs`."""

import sys

from crs.cli import main

if __name__ == "__main__":
    sys.exit(main())
