"""The data that updates are rehearsed with on GitHub. See .github/try-update.py."""

import importlib.util
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import launch
from app import backup, config, goals, journal, portfolio, pricealerts, rules, screens, watchlist
from app.main import app

FILE = config.ROOT / ".github" / "full_data.py"


@pytest.fixture
def full():
    spec = importlib.util.spec_from_file_location("full_data", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.fill()


def test_every_table_and_every_column_holds_something(full):
    """Anything MMI starts to keep must be added there, or updates would be rehearsed without it."""
    empty = []
    for name, path in backup._files().items():
        with closing(sqlite3.connect(path)) as con:
            for table in backup.TABLES[name]:
                for column in [c[1] for c in con.execute(f"PRAGMA table_info({table})")]:
                    if not con.execute(f"SELECT COUNT({column}) FROM {table}").fetchone()[0]:
                        empty.append(f"{table}.{column}")
    assert empty == []


def test_mmi_can_read_all_of_it(full):
    launch.read_everything()
    assert len(portfolio.saved()) == 6 and len(goals.saved()) == len(rules.saved()) == 2
    assert len(pricealerts.waiting()) == 2 and len(screens.saved()) == 1 and watchlist.saved() == (["KO", "MSFT"], 3)
    assert journal.saved()
    copy = TestClient(app).get("/api/portfolio/copy").text
    assert all(symbol in copy for symbol in ("AAPL", "GEV", "BND", "BTC"))


def test_a_backup_of_all_of_it_can_be_put_back(full):
    before = backup.snapshot()
    name = backup.make("manual", "Made by you")
    portfolio.delete(6)
    assert backup.snapshot() != before and len(portfolio.saved()) == 5
    backup.restore(backup.content(name))
    assert len(portfolio.saved()) == 6
