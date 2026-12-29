"""Paths and settings. Secrets come only from the environment or the git-ignored .env file."""

import logging
import os
import re
import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

from versions import data_folder

ROOT = Path(__file__).resolve().parents[2]
# The folder the user downloaded. An update runs from a folder inside it, and uses the same settings and data.
HOME = Path(os.environ.get("MMI_HOME") or ROOT)

DATA = data_folder(HOME, Path.home(), sys.platform, os.environ)
DATA.mkdir(parents=True, exist_ok=True)
os.umask(0o077)  # files made from here on are for this user only
load_dotenv(HOME / ".env")
load_dotenv(DATA / ".env")

# edgartools reads this when it is imported, so set it before any `import edgar`.
(DATA / "edgar").mkdir(exist_ok=True)
os.environ.setdefault("EDGAR_LOCAL_DATA_DIR", str(DATA / "edgar"))


def keep_private() -> None:
    """Close what earlier versions left readable for other accounts on this computer. Windows does this by itself."""
    if sys.platform == "win32":
        return
    if not os.environ.get("MMI_DATA"):  # a folder the user chose may hold other things
        DATA.chmod(0o700)
    for path in (HOME / ".env", DATA / ".env", *DATA.glob("*.db"), *DATA.glob("*.txt")):
        if path.is_file():
            path.chmod(0o600)


CONTACT = DATA / "contact.txt"
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


def setting(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


KEYS = (
    "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "ALPHA_VANTAGE_KEY", "SMTP_PASSWORD", "SMTP_USER", "ALERT_EMAIL",
    "SEC_IDENTITY",
)  # fmt: skip


class WithoutKeys(logging.Formatter):
    """What MMI says can go into a file. The user's keys and addresses never do, whatever an error quotes."""

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        for value in (sec_identity(), *map(setting, KEYS)):
            if value and len(value) > 3:
                text = text.replace(value, "(left out)")
        return text


def _from_env() -> str | None:
    value = os.environ.get("SEC_IDENTITY", "").strip()
    return value if "@" in value and "example.com" not in value else None


def _from_app() -> str | None:
    try:
        return CONTACT.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def sec_identity() -> str | None:
    """The contact the SEC asks automated clients to send, or None if it is not set yet."""
    return _from_env() or _from_app()


def contact_from() -> str | None:
    """Where the contact is kept: in the .env file, or typed into the app."""
    return "env" if _from_env() else "app" if _from_app() else None


def save_contact(name: str, email: str) -> None:
    """Keep the contact in a file that only this user can read. Raises ValueError if it cannot be a real one."""
    email = email.strip()
    if not EMAIL.fullmatch(email) or email.lower().endswith("example.com"):
        raise ValueError("That does not look like an email address.")
    # It is sent in a web request's header, which allows plain letters only.
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    plain = " ".join(re.sub(r"[^A-Za-z0-9.,'\- ]", " ", plain).split())
    if not name.strip():
        raise ValueError("The SEC asks for a name too.")
    CONTACT.touch(mode=0o600)
    CONTACT.write_text(f"{plain} {email}".strip(), encoding="utf-8")
