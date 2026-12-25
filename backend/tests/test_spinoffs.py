from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import accounts, backup, portfolio, selling, spun, year
from app.main import app
from tests.test_portfolio import bars, trade, world  # noqa: F401

client = TestClient(app)
DAY = "2025-06-10"
URL = "/api/portfolio/spin-offs"


@pytest.fixture
def split(world, monkeypatch):  # noqa: F811
    """AAA at $125 split off a fifth of its value: one NEW at $100 for every four shares."""
    monkeypatch.setitem(spun.KNOWN, ("AAA", DAY), {"NEW": 1 / 4})
    world["AAA"] = bars(100.0, splits={DAY: 1.25})
    world["NEW"] = bars(100.0)[DAY:]
    monkeypatch.setattr(backup, "before", lambda why: None)
    return world


def body(**more):
    return {"source": "AAA", "day": DAY, "account": 1, "symbol": "NEW", "shares": 2.5, "cash": False} | more


def test_finds_what_was_received(split):
    assert client.get(URL).json() == []
    portfolio.add([trade(day="2025-01-15", price=80), trade(day="2025-06-10", shares=99)])
    (one,) = client.get(URL).json()  # shares bought on the day itself came without it
    assert (one["from"], one["symbol"], one["day"], one["held"], one["shares"]) == ("AAA", "NEW", DAY, 10, 2.5)
    assert one["worth"] == pytest.approx(250) and not one["gone"] and one["typed"] is None


def test_adding_it_puts_the_gain_right_and_moves_nothing_else(split):
    portfolio.add([trade(price=125)])
    before = portfolio.view()
    assert before["total"]["gain"] == pytest.approx(-250)
    assert client.post(URL, json=body()).status_code == 204
    out = portfolio.view()
    rows = {h["symbol"]: h for h in out["holdings"]}
    assert out["total"]["gain"] == pytest.approx(0) and out["total"]["value"] == pytest.approx(1250)
    assert rows["AAA"]["gain"] == pytest.approx(0) and rows["NEW"]["gain"] == pytest.approx(0)
    # A fifth of the $1,250 paid went along.
    assert rows["AAA"]["average_cost"] == pytest.approx(100) and rows["NEW"]["average_cost"] == pytest.approx(100)
    assert not out["notes"] and client.get(URL).json() == []
    assert out["market"]["value"] == pytest.approx(before["market"]["value"])  # nothing was paid in
    assert {round(p["value"]) for p in out["curve"]} == {1250}
    done = year.view(2025)
    assert done["gain"] == pytest.approx(0) and done["bought"] == pytest.approx(1250)
    portfolio.delete(next(t["id"] for t in portfolio.saved() if t["source"]))
    assert len(client.get(URL).json()) == 1


def test_the_cost_and_the_day_of_purchase_go_along_for_tax(split):
    portfolio.add([trade(day="2024-02-01", shares=4, price=50), trade(day="2025-05-01", shares=4, price=100)])
    client.post(URL, json=body(shares=2))
    every = portfolio.saved()
    old = selling.lots(selling.steps("AAA", every))
    new = selling.lots(selling.steps("NEW", every))
    assert [(str(x["day"]), x["shares"], x["each"]) for x in old] == [("2024-02-01", 4, 40), ("2025-05-01", 4, 80)]
    assert [(str(x["day"]), x["shares"]) for x in new] == [("2024-02-01", 1), ("2025-05-01", 1)]
    assert [x["each"] for x in new] == pytest.approx([40, 80])
    portfolio.add([trade("NEW", "2025-07-01", "sell", 1, 100)])
    (sold,) = year.view(2025)["sales"]
    assert (sold["long"], sold["short"]) == (pytest.approx(60), 0)
    assert selling.check("NEW", None)["sale"]["gain"] == pytest.approx(20)


def test_cash_for_the_part_of_a_share(split):
    portfolio.add([trade(price=125)])
    client.post(URL, json=body(cash=True))
    out = portfolio.view()
    assert {h["symbol"]: h["shares"] for h in out["holdings"]} == {"AAA": 10, "NEW": 2}
    assert out["total"]["gain"] == pytest.approx(0)


def test_a_purchase_typed_in_by_hand_is_replaced(split):
    portfolio.add([trade(price=125), trade("NEW", "2025-06-12", shares=2.5, price=100)])
    (one,) = client.get(URL).json()
    assert one["typed"] == {"day": "2025-06-12", "shares": 2.5, "price": 100}
    client.post(URL, json=body())
    assert [t["day"] for t in portfolio.saved() if t["symbol"] == "NEW"] == [DAY]
    assert portfolio.view()["total"]["gain"] == pytest.approx(0)


def test_each_account_gives_from_its_own_shares(split):
    other = accounts.add("Roth", "", True)
    portfolio.add([trade(shares=8, price=125)])
    portfolio.add([trade(shares=4, price=50)], other)
    assert [(x["account"], x["shares"]) for x in client.get(URL).json()] == [(1, 2), (other, 1)]
    client.post(URL, json=body(shares=2))
    assert [x["account"] for x in client.get(URL).json()] == [other]
    rows = {h["symbol"]: h for h in portfolio.view()["holdings"]}
    # Two thirds of the shares gave up a fifth of the $1,200 that all of them cost.
    assert rows["AAA"]["average_cost"] == pytest.approx((1200 - 1200 * 0.2 * 2 / 3) / 12)
    client.post(URL, json=body(shares=1, account=other))
    out = accounts.view()
    assert sum(p["gain"] for p in out["parts"]) == pytest.approx(out["total"]["gain"])
    assert out["total"]["gain"] == pytest.approx(300)


def test_moving_the_old_company_later_keeps_the_sum(split):
    other = accounts.add("New broker", "", False)
    portfolio.add([trade(price=125)])
    client.post(URL, json=body())
    accounts.move("AAA", date(2025, 9, 1), 10, 1, other)
    out = accounts.view()
    assert sum(p["gain"] for p in out["parts"]) == pytest.approx(out["total"]["gain"], abs=1e-6)
    assert accounts.view("1")["holdings"][0]["gain_pct"] is None  # nothing was paid in that account


def test_an_unknown_new_company_is_typed_in_and_checked(world):  # noqa: F811
    world["AAA"], world["XYZ"] = bars(100.0, splits={DAY: 1.253}), bars(50.6)[DAY:]
    portfolio.add([trade(price=125.3)])
    (one,) = client.get(URL).json()
    assert one["symbol"] is None and one["worth"] == pytest.approx(253)
    wrong = client.post(URL, json=body(symbol="XYZ", shares=50))
    assert wrong.status_code == 422 and "Check the ticker" in wrong.json()["detail"]
    assert client.post(URL, json=body(symbol="XYZ", shares=5)).status_code == 204
    assert portfolio.view()["total"]["gain"] == pytest.approx(0) and client.get(URL).json() == []


@pytest.mark.parametrize(
    "wrong",
    [{"shares": 3}, {"shares": 0}, {"shares": -1}, {"source": "BBB"}, {"day": "2025-06-11"}, {"account": 9}]
    + [{"symbol": "GONE"}, {"symbol": "AAA"}],
)
def test_what_cannot_be_right_is_refused(split, wrong):
    portfolio.add([trade(price=125)])
    answer = client.post(URL, json=body(**wrong))
    assert answer.status_code == 422 and len(portfolio.saved()) == 1, answer.text
    assert client.post(URL, json=body()).status_code == 204
    assert client.post(URL, json=body()).status_code == 422  # twice


def test_a_new_company_without_prices_is_named_but_not_added(split):
    del split["NEW"]
    portfolio.add([trade(price=125)])
    (one,) = client.get(URL).json()
    assert one["symbol"] == "NEW" and one["gone"] and one["shares"] == 2.5


def test_two_companies_on_one_day_with_a_merger_of_shares(world, monkeypatch):  # noqa: F811
    monkeypatch.setitem(spun.KNOWN, ("AAA", DAY), {"ONE": 1 / 5, "TWO": 1 / 10})
    monkeypatch.setitem(spun.MERGED, ("AAA", DAY), 1 / 2)
    monkeypatch.setattr(backup, "before", lambda why: None)
    # At $100 before, $10 went to the new ones, and two of the $90 shares became one of $180.
    world["AAA"] = bars(180.0, splits={DAY: 1 / 2 * 100 / 90})
    world["ONE"], world["TWO"] = bars(25.0)[DAY:], bars(50.0)[DAY:]
    portfolio.add([trade(shares=100, price=100)])
    found = {x["symbol"]: x for x in client.get(URL).json()}
    assert {s: (x["held"], x["shares"], round(x["worth"])) for s, x in found.items()} == {
        "ONE": (100, 20, 500),
        "TWO": (100, 10, 500),
    }
    for s in found:
        assert client.post(URL, json=body(symbol=s, shares=found[s]["shares"])).status_code == 204
    out = portfolio.view()
    rows = {h["symbol"]: h for h in out["holdings"]}
    assert rows["AAA"]["shares"] == pytest.approx(50) and out["total"]["gain"] == pytest.approx(0)
    assert rows["AAA"]["average_cost"] == pytest.approx(180) and rows["ONE"]["average_cost"] == pytest.approx(25)
    assert sum(h["average_cost"] * h["shares"] for h in rows.values()) == pytest.approx(10_000)


def test_known_days_are_read_right():
    at = lambda *days: pd.DatetimeIndex(days)  # noqa: E731
    real, off = spun.divide("HON", pd.Series([1.061, 0.9535], index=at("2025-10-30", "2026-06-29")))
    assert dict(real) == {pd.Timestamp("2026-06-29"): 0.5} and list(off) == pytest.approx([1.061, 1.907])
    real, off = spun.divide("SNX", pd.Series([2.0], index=at("2020-12-01")))  # looks like a split, and is none
    assert real.empty and list(off) == [2.0]
    real, off = spun.divide("AAPL", pd.Series([4.0, 0.0], index=at("2020-08-31", "2020-09-01")))
    assert list(real) == [4.0] and off.empty
    assert all(k in spun.KNOWN for k in spun.MERGED)
    assert all(portfolio.SYMBOL.fullmatch(s) for (p, _), new in spun.KNOWN.items() for s in (p, *new))


def test_a_saved_copy_brings_it_back(split):
    portfolio.add([trade(price=125)])
    assert "split off" not in portfolio.as_csv(portfolio.saved())
    client.post(URL, json=body())
    text = portfolio.as_csv(portfolio.saved()).encode()
    assert all(not t["add"] for t in portfolio.look(text)["trades"])
    portfolio.delete_all()
    client.post("/api/portfolio/import", json={"trades": portfolio.look(text)["trades"]})
    assert portfolio.view()["total"]["gain"] == pytest.approx(0) and client.get(URL).json() == []


def test_removing_a_stock_takes_what_it_gave_along(split):
    portfolio.add([trade(), trade(symbol="BBB")])
    client.post(URL, json=body())
    portfolio.add([trade(symbol="NEW", day="2025-07-01", shares=1)])  # bought, so it stays
    assert client.delete("/api/portfolio/stocks/AAA").status_code == 204
    assert [(t["symbol"], t["source"]) for t in portfolio.saved()] == [("BBB", None), ("NEW", None)]


def test_what_was_received_can_be_removed_alone_but_not_after_it_was_sold(split):
    portfolio.add([trade()])
    client.post(URL, json=body())
    portfolio.add([trade(symbol="NEW", day="2025-07-01", side="sell", shares=2)])
    answer = client.delete("/api/portfolio/stocks/AAA")
    assert answer.status_code == 422 and "Remove NEW first" in answer.json()["detail"]
    assert len(portfolio.saved()) == 3
    assert client.delete("/api/portfolio/stocks/NEW").status_code == 204
    assert len(client.get(URL).json()) == 1  # asked again
    assert client.delete("/api/portfolio/stocks/AAA").status_code == 204 and portfolio.saved() == []
