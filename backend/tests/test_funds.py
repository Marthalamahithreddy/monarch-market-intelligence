import json

import pandas as pd
import pytest

from app import feeds, funds, market

XML = """<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData>
<genInfo><repPdDate>2026-09-30</repPdDate></genInfo><invstOrSecs>
<invstOrSec><name>NVIDIA Corp</name><cusip>67066G104</cusip><identifiers><isin value="US67066G1040"/></identifiers>
  <pctVal>60</pctVal><assetCat>EC</assetCat><issuerCat>CORP</issuerCat></invstOrSec>
<invstOrSec><name>Linde PLC</name><cusip>000000000</cusip><identifiers><ticker value="LIN"/></identifiers>
  <pctVal>20</pctVal><assetCat>EC</assetCat><issuerCat>CORP</issuerCat></invstOrSec>
<invstOrSec><name>US Treasury</name><cusip>912810TA6</cusip><pctVal>15</pctVal><assetCat>DBT</assetCat></invstOrSec>
<invstOrSec><name>Some Bond Fund</name><cusip>46434G103</cusip><pctVal>4</pctVal></invstOrSec>
<invstOrSec><name>Cash fund</name><cusip>N/A</cusip><pctVal>1</pctVal><assetCat>STIV</assetCat></invstOrSec>
</invstOrSecs></formData></edgarSubmission>"""


def test_a_filing_is_read():
    out = funds.read(XML)
    assert (out["date"], out["bonds"]) == ("2026-09-30", 15)
    assert [(r["name"], r["cusip"], r["ticker"], r["weight"], r["fund"]) for r in out["rows"]] == [
        ("NVIDIA Corp", "67066G104", None, 60, False),
        ("Linde PLC", None, "LIN", 20, False),
        ("Some Bond Fund", "46434G103", None, 4, True),
    ]


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Alphabet Inc., Class A", "ALPHABET INC"),
        ("Taiwan Semiconductor Manufacturing Company Limited", "Taiwan Semiconductor Manufacturing Co Ltd"),
        ("The Coca-Cola Company", "Coca-Cola Co"),
        ("McDonald's Corporation", "MCDONALDS CORP"),
    ],
)
def test_names_that_are_the_same_company(one, other):
    assert funds.plain_name(one) == funds.plain_name(other)


def test_names_that_are_not():
    assert funds.plain_name("Bank of America Corp") != funds.plain_name("Bank of New York Mellon Corp")
    assert funds.plain_name("The Group Inc")  # never empty, or strangers would be added together


def row(name, weight, symbol=None, cusip=None, fund=False):
    return {"name": name, "weight": weight, "symbol": symbol, "cusip": cusip, "fund": fund}


def test_weights_follow_prices_since_the_list():
    close = pd.DataFrame(
        {"NVDA": [100.0, 100.0, 50.0], "AAPL": [100.0, 100.0, 150.0]},
        index=pd.DatetimeIndex(["2026-09-29", "2026-09-30", "2026-12-22"]),
    )
    rows = [row("Nvidia", 40, "NVDA"), row("Apple", 40, "AAPL"), row("Foreign", 15)]
    out = funds.to_today(rows, "2026-09-30", close)
    assert [r["weight"] for r in out] == pytest.approx([20, 60, 15])  # and the whole stays 95
    assert funds.to_today(rows, "2020-01-01", close) == rows


BOOK = {
    "SPY": [row("NVIDIA Corp", 8, "NVDA", "67066G104"), row("Alphabet Inc", 3, "GOOGL", "02079K305")]
    + [row("Alphabet Inc", 2, "GOOG", "02079K107"), row("Linde PLC", 1, None), row("Rest", 85, "XYZ", "852234103")],
    "AOR": [row("S&P 500 ETF", 50, "SPY", "78462F103", True)],
}


@pytest.fixture
def book(monkeypatch):
    codes = {"NVDA": "67066G104", "GOOGL": "02079K305", "LIN": "G54950103", "SPY": "78462F103"}
    monkeypatch.setattr(funds, "_codes", lambda: ({}, codes))

    def inside(symbol):
        if symbol not in BOOK:
            raise market.DataUnavailable("no list")
        extra = {"bonds": 49.0 if symbol == "AOR" else 0.0, "date": "2026-09-30", "url": "u", "full": True}
        return {"rows": BOOK[symbol], **extra}

    return lambda *held: funds.look_through(
        [{"symbol": s, "name": n, "weight": w} for s, n, w in held], lambda s: s in ("SPY", "AOR", "GLD"), inside
    )


def by_symbol(out):
    return {c["symbol"]: round(c["weight"], 6) for c in out["companies"]}


def test_direct_and_through_a_fund_add_up(book):
    out = book(("SPY", "SPDR", 50.0), ("NVDA", "NVIDIA Corporation", 30.0), ("LIN", "Linde plc", 20.0))
    shares = by_symbol(out)
    assert shares["NVDA"] == 34
    assert shares["LIN"] == 20.5  # matched by name, because the fund's list has no code for it
    assert shares["GOOGL"] == 2.5  # both share classes
    nvidia = next(c for c in out["companies"] if c["symbol"] == "NVDA")
    assert (nvidia["direct"], nvidia["through"]) == (30, [{"symbol": "SPY", "weight": 4}])
    assert sum(c["weight"] for c in out["companies"]) + out["rest"] + out["bonds"] + out["other"] == pytest.approx(100)


def test_a_fund_inside_a_fund_is_opened(book):
    out = book(("AOR", "60/40", 100.0))
    assert by_symbol(out)["NVDA"] == 4
    assert out["companies"][0]["through"][0]["symbol"] == "AOR"
    assert (out["bonds"], round(out["other"], 6)) == (49, 1.5)


def test_a_fund_without_a_list_counts_as_other(book):
    out = book(("GLD", "Gold", 40.0), ("NVDA", "NVIDIA", 60.0))
    assert (out["unread"], out["other"], by_symbol(out)) == (["GLD"], 40, {"NVDA": 60})


def test_a_portfolio_without_funds_needs_none_of_this(monkeypatch):
    monkeypatch.setattr(market, "profile", lambda s: {"fund": False})
    held = [{"symbol": "NVDA", "name": "NVIDIA", "weight": 100.0}]
    assert funds.of_portfolio(held) is None
    assert funds.of_portfolio([]) is None
    assert funds.of_portfolio([{**held[0], "weight": None}]) is None


def test_a_list_is_kept_for_a_day(tmp_path, monkeypatch):
    calls = []
    saved = {"date": None, "bonds": 0.0, "rows": [], "url": "u"}
    monkeypatch.setattr(feeds, "SAVED", tmp_path)
    monkeypatch.setattr(feeds, "DB", tmp_path / "feeds.db")
    monkeypatch.setattr(funds, "sec_identity", lambda: "a@b.c")
    monkeypatch.setattr(market, "history", lambda: {"Close": pd.DataFrame()})
    monkeypatch.setattr(funds, "_fetch", lambda s: calls.append(s) or saved)
    for _ in range(2):
        funds.inside.clear()
        assert funds.inside("SPY")["full"]
    funds.inside.clear()
    assert calls == ["SPY"] and json.loads((tmp_path / "fund_SPY.json").read_text()) == saved
