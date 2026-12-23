"""Paths and settings. Secrets come only from the environment or the git-ignored .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
load_dotenv(ROOT / ".env")

# edgartools reads this when it is imported, so set it before any `import edgar`.
(DATA / "edgar").mkdir(exist_ok=True)
os.environ.setdefault("EDGAR_LOCAL_DATA_DIR", str(DATA / "edgar"))


def setting(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


def sec_identity() -> str | None:
    """The contact the SEC asks automated clients to send, or None if it is not set yet."""
    value = os.environ.get("SEC_IDENTITY", "").strip()
    return value if "@" in value and "example.com" not in value else None
