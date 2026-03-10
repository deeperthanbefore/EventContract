"""
Pytest configuration for price_engine tests.

This file ensures that the price_engine package is importable from tests.
"""

import sys
from pathlib import Path

# Add the price_engine directory to the Python path
price_engine_dir = Path(__file__).parent.parent
sys.path.insert(0, str(price_engine_dir))
