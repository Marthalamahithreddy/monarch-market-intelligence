import pandas as pd
import pytest

from app import market


@pytest.fixture(autouse=True)
def listed(monkeypatch):
    rows = [
        ("AAPL", "Apple Inc.", False),
        ("SYRE", "Spyre Therapeutics Inc.", False),
        ("AVD", "American Vanguard Corporation", False),
        ("SPYG", "SPDR Portfolio S&P 500 Growth ETF", True),
        ("SPY", "SPDR S&P 500 ETF Trust", True),
        ("VOO", "Vanguard S&P 500 ETF", True),
        ("VAW", "Vanguard Materials Index Fund", True),
    ]
    monkeypatch.setattr(market, "directory", lambda: pd.DataFrame(rows, columns=["symbol", "name", "fund"]))
    monkeypatch.setattr(market, "quotes", lambda: {"AAPL": {"marketCap": 4e12}})


def found(text):
    return [r["symbol"] for r in market.search(text)]


def test_a_fund_is_found_by_its_ticker_before_a_company_that_only_sounds_like_it():
    assert found("SPY") == ["SPY", "SPYG", "SYRE"]


def test_well_known_funds_come_first():
    assert found("vanguard") == ["VOO", "VAW", "AVD"]
    assert found("s&p 500")[:2] == ["VOO", "SPY"]


def test_companies_come_before_funds():
    assert found("app") == ["AAPL"]
