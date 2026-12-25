from datetime import date

import pandas as pd
import pytest

from app import market, portfolio, tables, watchlist
from app.spun import is_split

DAYS = pd.bdate_range("2024-01-01", "2026-06-30")
END = DAYS[-1]


def bars(price=100.0, splits=None, dividends=None) -> pd.DataFrame:
    """A flat price in today's shares, as Yahoo gives it."""
    frame = pd.DataFrame({"Close": price, "High": price * 1.01, "Low": price * 0.99}, index=DAYS)
    for name, events in (("Stock Splits", splits), ("Dividends", dividends)):
        frame[name] = 0.0
        for day, value in (events or {}).items():
            frame.loc[pd.Timestamp(day), name] = value
    return frame


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Prices by ticker. A test changes them by assigning to the dictionary."""
    prices = {"AAA": bars(), "BBB": bars(50.0), "SPY": bars(400.0)}

    def daily(symbol, years, adjusted):
        if symbol not in prices:
            raise market.DataUnavailable(f"No price history found for {symbol}.")
        return prices[symbol]

    def quote(symbol):
        close = daily(symbol, 5, False)["Close"].iloc[-1]
        time = END.tz_localize(market.NY).timestamp() + 16 * 3600
        return {"name": symbol, "price": close, "price_time": time, "change_pct": 1.0} | {
            "market_cap": None,
            "price_source": "test",
            "old": False,
        }

    monkeypatch.setattr(portfolio, "DB", tmp_path / "p.db")
    monkeypatch.setattr(market, "daily", daily)
    monkeypatch.setattr(watchlist, "latest_quote", quote)
    monkeypatch.setattr(market, "profile", lambda s: {"sector": "Tech" if s == "AAA" else None})
    return prices


def trade(symbol="AAA", day="2025-01-15", side="buy", shares=10.0, price=100.0, fee=0.0) -> dict:
    return portfolio.tidy(
        {"symbol": symbol, "day": date.fromisoformat(day), "side": side, "shares": shares, "price": price, "fee": fee}
    )


def test_gain_counts_price_dividends_and_fees(world):
    world["AAA"] = bars(110.0, dividends={"2025-01-15": 5.0, "2025-06-02": 1.0, "2026-01-05": 1.0})
    portfolio.add([trade(fee=2.0), trade(day="2025-09-01", side="sell", shares=4.0, price=120.0, fee=1.0)])
    out = portfolio.view()
    (held,) = out["holdings"]
    # The dividend on the day of purchase goes to the previous owner.
    assert held["dividends"] == pytest.approx(10 + 6)
    assert held["gain"] == pytest.approx(6 * 110 + (480 - 1) + 16 - 1002)
    assert held["average_cost"] == pytest.approx(100.2)
    assert out["total"]["gain"] == pytest.approx(held["gain"])


def test_a_split_after_the_purchase_changes_shares_but_not_cost(world):
    world["AAA"] = bars(25.0, splits={"2025-06-10": 4.0})
    portfolio.add([trade(shares=10, price=100.0)])
    portfolio.add([trade(day="2025-07-01", side="sell", shares=40, price=25.0)])  # only possible after the split
    (sold,) = portfolio.view()["sold"]
    assert sold["gain"] == pytest.approx(0)


def test_a_spin_off_does_not_create_shares(world):
    # Yahoo lowers the old prices by the odd ratio: a real $128.10 is shown as $100.
    world["AAA"] = bars(100.0, splits={"2025-06-10": 1.281})
    portfolio.add([trade(shares=10, price=128.1)])
    out = portfolio.view()
    assert out["holdings"][0]["shares"] == 10
    assert out["holdings"][0]["gain"] == pytest.approx(-281)
    assert not out["notes"]  # the page asks about the shares received
    before = next(p for p in out["curve"] if p["date"] == "2025-03-03")
    assert before["value"] == pytest.approx(1281)


def test_an_odd_merger_of_shares_is_pointed_out(world):
    world["AAA"] = bars(100.0, splits={"2025-06-10": 0.4725})
    portfolio.add([trade(shares=10, price=100)])
    assert any("Check your number of shares" in n for n in portfolio.view()["notes"])


def test_dividends_before_a_spin_off_are_the_ones_really_paid(world):
    spin = {"2025-06-10": 1.253}
    # Yahoo lowers most companies' old dividends by the ratio, here from $0.08.
    world["AAA"] = bars(100.0, splits=spin, dividends={"2025-03-03": 0.063847, "2025-09-02": 0.28})
    # It leaves others, such as AT&T's, at the true amount.
    world["BBB"] = bars(50.0, splits={"2025-06-10": 1.324}, dividends={"2025-03-03": 0.52, "2025-09-02": 0.278})
    portfolio.add([trade(shares=100, price=125.3), trade("BBB", shares=100, price=66.2)])
    paid = {h["symbol"]: h["dividends"] for h in portfolio.view()["holdings"]}
    assert paid["AAA"] == pytest.approx(8 + 28, abs=0.001)
    assert paid["BBB"] == pytest.approx(52 + 27.8)


def test_shares_bought_today_only_moved_from_the_price_paid(world):
    # The quote says +1% today, so yesterday's price was 99.01.
    portfolio.add([trade(shares=10)])
    assert portfolio.view()["total"]["day_change"] == pytest.approx(10 * (100 - 100 / 1.01))
    portfolio.add([trade(day=END.date().isoformat(), shares=5, price=99.5)])
    assert portfolio.view()["total"]["day_change"] == pytest.approx(10 * (100 - 100 / 1.01) + 5 * 0.5)
    # A sale today counts up to the price received.
    portfolio.add([trade(day=END.date().isoformat(), side="sell", shares=15, price=101.0)])
    expected = 10 * (101 - 100 / 1.01) + 5 * 1.5
    assert portfolio.view()["total"]["day_change"] == pytest.approx(expected)


def test_a_saved_copy_can_be_read_back_without_change(world):
    portfolio.add([trade(shares=1 / 3, price=99.123456, fee=0.35), trade("BBB", day="2025-03-03", shares=2, price=50)])
    portfolio.add([trade(day="2025-02-03", side="sell", shares=0.1, price=101.0)])
    before = [{k: v for k, v in t.items() if k != "id"} for t in portfolio.saved()]
    text = portfolio.as_csv(portfolio.saved())
    assert [t["kind"] for t in portfolio.look(text.encode())["trades"]] == ["same"] * 3
    portfolio.delete_all()
    restored = portfolio.look(text.encode())
    assert restored["problems"] == []
    portfolio.add(restored["trades"])
    assert [{k: v for k, v in t.items() if k != "id"} for t in portfolio.saved()] == before


@pytest.mark.parametrize(("ratio", "real"), [(4, True), (1.5, True), (0.125, True), (1.05, True), (1.281, False)])
def test_real_splits_are_told_apart_from_spin_offs(ratio, real):
    assert is_split(ratio) is real


def test_shares_never_bought_cannot_be_sold_or_left_behind(world):
    portfolio.add([trade(shares=10)])
    with pytest.raises(portfolio.BadTrade, match="more AAA shares"):
        portfolio.add([trade(day="2025-02-03", side="sell", shares=11)])
    portfolio.add([trade(day="2025-02-03", side="sell", shares=10)])
    with pytest.raises(portfolio.BadTrade):  # deleting the purchase would leave the sale alone
        portfolio.delete(next(t["id"] for t in portfolio.saved() if t["side"] == "buy"))
    assert len(portfolio.saved()) == 2


def test_yearly_return():
    start, today = date(2024, 1, 1), date(2026, 1, 1)  # 731 days
    assert portfolio.yearly_return([(start, -100.0)], 121.0, today) == pytest.approx(10, abs=0.02)
    # Money added halfway only had one year to grow.
    flows = [(start, -100.0), (date(2025, 1, 1), -100.0)]
    assert portfolio.yearly_return(flows, 121 + 110, today) == pytest.approx(10, abs=0.03)
    assert portfolio.yearly_return([(start, -100.0)], 0.0, today) is None
    assert portfolio.yearly_return([(date(2025, 6, 1), -100.0)], 150.0, today) is None  # under a year


def test_the_index_fund_gets_the_same_payments():
    close = pd.Series([100.0, 200.0, 400.0], index=pd.DatetimeIndex(["2025-01-01", "2025-06-02", "2026-01-01"]))
    flows = [(date(2025, 1, 1), -1000.0), (date(2025, 5, 31), 500.0)]  # a Saturday counts on the Monday
    assert list(portfolio.same_money_in(close, flows)) == [1000, 1500, 3000]
    # Taking out more than the fund would have held cannot be compared.
    assert portfolio.same_money_in(close, [flows[0], (date(2025, 6, 2), 2500.0)]) is None


def test_the_same_trades_in_the_index_give_the_same_result(world):
    portfolio.add([trade("SPY", price=400.0), trade("SPY", "2025-08-01", "sell", 3, 400.0)])
    out = portfolio.view()
    assert out["market"]["value"] == pytest.approx(out["total"]["value"])
    assert out["market"]["yearly"] == pytest.approx(out["total"]["yearly"], abs=1e-6)
    assert all(p["value"] == pytest.approx(p["market"]) for p in out["curve"])


def test_weights_and_a_missing_price(world):
    portfolio.add([trade(shares=6), trade("BBB", shares=8, price=50.0)])
    out = portfolio.view()
    assert [(h["symbol"], h["weight"]) for h in out["holdings"]] == [("AAA", 60), ("BBB", 40)]
    assert out["sectors"] == [{"name": "Tech", "weight": 60}, {"name": "Funds and other", "weight": 40}]
    del world["BBB"]
    out = portfolio.view()
    assert out["total"] is None  # a total without one of the stocks would be wrong
    assert out["holdings"][0]["weight"] is None
    assert "BBB" in out["notes"][0]


def test_a_mistyped_price_is_pointed_out(world):
    portfolio.add([trade(price=1000.0)])
    assert "Check your AAA trade on Jan 15, 2025" in portfolio.view()["notes"][0]


SCHWAB = """"Transactions for account ...123"
"Date","Action","Symbol","Description","Quantity","Price","Fees & Comm","Amount"
"01/15/2025 as of 01/14/2025","Buy","AAA","AAA INC","1,000","$100.50","$1.00","-$100,501.00"
"02/03/2025","Sell","AAA","AAA INC","200","$101.00","","$20,200.00"
"02/04/2025","Cash Dividend","AAA","AAA INC","","","","$12.00"
"02/05/2025","Buy to Open","AAA 03/21/2025 90.00 P","PUT","1","$1.00","$0.65","-$100.65"
"Transactions Total","","","","","","","$1.00"
"""
ROBINHOOD = """"Activity Date","Settle Date","Instrument","Description","Trans Code","Quantity","Price","Amount"
"1/5/2026","1/6/2026","BRK.B","Berkshire","Buy","0.5","$480.00","($240.00)"
"""
FIDELITY = """

Run Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)
 01/15/2025,"YOU BOUGHT AAA INC (AAA) (Cash)", AAA,AAA INC,Cash,10,100.00,1.00,0.05,-1001.05
 01/20/2025,"YOU SOLD AAA INC (AAA) (Cash)", AAA,AAA INC,Cash,-4,101.00,,,404
"""


def brief(trades):
    return [(t["day"], t["side"], t["symbol"], t["shares"], t["price"], round(t["fee"], 2)) for t in trades]


def read_csv(text):
    return portfolio.read_rows(tables.read(text.encode())[""])


def test_brokers_files_are_read():
    trades, problems = read_csv(SCHWAB)
    assert brief(trades) == [
        ("2025-01-15", "buy", "AAA", 1000, 100.5, 1),
        ("2025-02-03", "sell", "AAA", 200, 101, 0),
    ]
    assert problems == ["2 lines are not a purchase or sale of shares, such as a dividend, a transfer or an option."]
    assert brief(read_csv(ROBINHOOD)[0]) == [("2026-01-05", "buy", "BRK-B", 0.5, 480, 0)]
    assert brief(read_csv(FIDELITY)[0]) == [
        ("2025-01-15", "buy", "AAA", 10, 100, 1.05),
        ("2025-01-20", "sell", "AAA", 4, 101, 0),
    ]


def test_day_first_dates_are_recognised_from_the_whole_file():
    text = "date,symbol,side,shares,price\n03/04/2025,AAA,buy,1,100\n25/04/2025,AAA,buy,1,100\n"
    assert [t["day"] for t in read_csv(text)[0]] == ["2025-04-03", "2025-04-25"]
    with pytest.raises(portfolio.BadTrade, match="two date orders"):
        read_csv(text + "04/25/2025,AAA,buy,1,100\n")


def test_a_file_without_the_needed_columns_is_refused():
    with pytest.raises(portfolio.BadTrade, match="must name the columns"):
        read_csv("a,b\n1,2\n")


def test_importing_the_same_file_twice_adds_nothing(world):
    text = "date,symbol,side,shares,price\n" + "2025-01-15,AAA,buy,1,100\n" * 2 + "2025-01-15,ZZZ,buy,1,100\n"
    first = portfolio.look(text.encode())
    assert [t["add"] for t in first["trades"]] == [True, True]  # two equal purchases can both be real
    assert first["trades"][0]["why"] is None and "same as another line" in first["trades"][1]["why"]
    assert "ZZZ" in first["problems"][0]
    portfolio.add(first["trades"])
    again = portfolio.look(text.encode())
    assert [(t["kind"], t["add"]) for t in again["trades"]] == [("same", False)] * 2


@pytest.mark.parametrize("bad", [{"symbol": "RELIANCE.NS"}, {"day": "2999-01-01"}, {"shares": -1.0}, {"price": 0.0}])
def test_impossible_trades_are_refused(bad):
    with pytest.raises(portfolio.BadTrade):
        trade(**bad)
