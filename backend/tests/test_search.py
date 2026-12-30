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
        ("KO", "The Coca-Cola Company", False),
        ("MCD", "McDonald\u2019s Corp.", False),
        ("VOO", "Vanguard S&P 500 ETF", True),
        ("VAW", "Vanguard Materials Index Fund", True),
    ]
    monkeypatch.setattr(market, "tickers", lambda: pd.DataFrame(rows, columns=["symbol", "name", "fund"]))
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


def test_marks_inside_a_name_need_not_be_typed():
    assert found("coca cola") == found("coca-cola") == found("Coca, Cola") == ["KO"]
    assert found("mcdonalds") == found("McDonald's") == ["MCD"]
    assert found("&&&") == found("---") == []


def names(monkeypatch, *more):
    rows = [(s, n, f) for s, n, f in more]
    monkeypatch.setattr(market, "tickers", lambda: pd.DataFrame(rows, columns=["symbol", "name", "fund"]))
    market._words.clear()


BIG = [
    ("JPM", "JPMorgan Chase & Co.", False),
    ("XEMD", "BondBloxx JP Morgan USD Emerging Markets Bond ETF", True),
    ("GOOGL", "Alphabet Inc.", False),
    ("DEPW", "Google DeepMind AI Lab Ecosystem ETF", True),
    ("MSFT", "Microsoft Corporation", False),
    ("ENB", "Enbridge Inc.", False),
    ("AMZN", "Amazon.com, Inc.", False),
    ("JNJ", "Johnson & Johnson", False),
    ("GOLD", "Gold.com, Inc.", False),
    ("GLD", "SPDR Gold Shares", True),
]


@pytest.mark.parametrize(
    ("typed", "first"),
    [
        ("JP Morgan", "JPM"),
        ("google", "GOOGL"),
        ("johnson and johnson", "JNJ"),
        ("bitcoin", "BTC-USD"),
        ("gold", "GOLD"),
    ],
)
def test_everyday_names_and_spaces_find_the_company(monkeypatch, typed, first):
    names(monkeypatch, *BIG)
    assert found(typed)[0] == first


@pytest.mark.parametrize(
    ("typed", "meant"), [("microsft", "MSFT"), ("enbrige", "ENB"), ("amazn", "AMZN"), ("zzzzqq", None), ("abc", None)]
)
def test_a_wrong_letter_brings_a_guess_that_says_so(monkeypatch, typed, meant):
    names(monkeypatch, *BIG)
    assert [(r["symbol"], r["alike"]) for r in market.search(typed)] == ([(meant, True)] if meant else [])
    assert not any("alike" in r for r in market.search("apple"))
