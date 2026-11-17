#!/usr/bin/env python3
"""Zero-install entry point: `python witness.py --root ... check`."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from witnesspkg.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
