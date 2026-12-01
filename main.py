#!/usr/bin/env python3
"""
Development entry point for NASA Mission Control integration.

:copyright: (c) 2025 by Meir Miyara.
:license: MPL-2.0, see LICENSE for more details.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

if __name__ == "__main__":
    from uc_intg_nasa import main

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Integration stopped by user")
