"""Project paths and market settings."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB = DATA_DIR / "warehouse" / "properties.sqlite3"
MARKET = "Lagos, Nigeria"
CURRENCY = "NGN"
