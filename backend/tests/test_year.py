from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from test_portfolio import DAYS, bars, trade, world  # noqa: F401

from app import accounts, market, portfolio, year
from app.main import app

client = TestClient(app)


@pytest.fixture
def now(world, monkeypatch):  # noqa: F811
    """June 30, 2026, the last day with a price."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 6, 30, 18, tzinfo=tz)

    monkeypatch.setattr(year, "datetime", Clock)
    return world


def rising(first, last):
    """From one price to another at the end of 2025, and flat from there."""
    frame = bars(1.0)
    old = DAYS.year < 2026
    for name, by in (("Close", 1), ("High", 1.01), ("Low", 0.99)):
        frame.loc[old, name] = first * by
        frame.loc[~old, name] = last * by
    return frame


def test_each_year_starts_where_the_last_one_ended(now):
    now["AAA"] = rising(100.0, 130.0)
    portfolio.add([trade(shares=10, price=90.0, fee=5.0), trade(day="2026-02-02", shares=10, price=125.0, fee=1.0)])
    old, new = year.view(2025), year.view(2026)
    assert (old["start"], old["end"], old["bought"], old["fees"]) == (0, 1000, 900, 5)
    assert old["gain"] == pytest.approx(95) and old["over"]
    assert new["start"] == old["end"] and new["end"] == 2600 and not new["over"]
    assert new["gain"] == pytest.approx(10 * 30 + 10 * 5 - 1)
    # Together they are the gain on the portfolio page.
    assert old["gain"] + new["gain"] == pytest.approx(portfolio.view()["total"]["gain"])
    assert new["years"] == [2026, 2025]


def test_dividends_count_in_the_year_of_their_day(now):
    now["AAA"] = bars(dividends={"2025-12-31": 1.0, "2026-01-02": 2.0})
    portfolio.add([trade()])
    assert [year.view(y)["dividends"] for y in (2025, 2026)] == [10, 20]


def test_sales_are_split_by_how_long_the_shares_were_held(now):
    portfolio.add(
        [
            trade(day="2024-06-03", shares=5, price=80.0),
            trade(day="2025-12-01", shares=5, price=90.0),
            trade(day="2026-03-02", side="sell", shares=8, price=100.0, fee=8.0),
        ]
    )
    out = year.view(2026)
    (sale,) = out["sales"]
    assert sale["long"] == pytest.approx(5 * (99 - 80)) and sale["short"] == pytest.approx(3 * (99 - 90))
    assert sale["gain"] == pytest.approx(sale["long"] + sale["short"])
    assert out["realised"] == {"long": pytest.approx(95), "short": pytest.approx(27)}
    assert out["retirement"] is None and year.view(2025)["sales"] == []


def test_a_retirement_account_is_counted_apart(now):
    ira = accounts.add("IRA", "", True)
    portfolio.add([trade(price=90.0), trade(day="2026-03-02", side="sell", shares=2, price=100.0)], ira)
    portfolio.add([trade(price=95.0), trade(day="2026-03-02", side="sell", shares=2, price=100.0)])
    out = year.view(2026)
    assert out["realised"] == {"long": pytest.approx(10), "short": 0} and out["retirement"] == pytest.approx(20)
    assert len(year.view(2026, str(ira))["sales"]) == 1


def test_a_split_later_does_not_change_an_old_year(now):
    portfolio.add([trade(price=80.0), trade(day="2025-09-02", side="sell", shares=4, price=100.0)])
    before = year.view(2025)
    now["AAA"] = bars(25.0, splits={"2026-03-10": 4.0})
    # Yahoo gives old prices in today's shares.
    after = year.view(2025)
    for key in ("bought", "sold", "gain", "end"):
        assert after[key] == pytest.approx(before[key])
    assert after["sales"][0]["shares"] == 4 and after["sales"][0]["gain"] == pytest.approx(80)


def test_the_fund_gets_the_same_money_on_the_same_days(now):
    now["SPY"] = rising(400.0, 440.0)
    now["AAA"] = rising(100.0, 130.0)
    portfolio.add([trade(shares=10)])
    assert year.view(2026)["market"]["gain"] == pytest.approx(100)  # $1,000 in a fund that rose by 10%
    assert year.view(2025)["market"]["gain"] == pytest.approx(0)
    portfolio.add([trade(day="2026-02-02", side="sell", shares=10, price=130.0)])
    out = year.view(2026)
    assert out["gain"] == pytest.approx(300) and out["market"]["gain"] is None  # more taken out than it would hold


def test_a_year_that_cannot_be_added_up_says_so(now):
    assert client.get("/api/portfolio/year").json() == {"years": [], "year": 2026}
    portfolio.add([trade()])
    assert "2024" in client.get("/api/portfolio/year?of=2024").json()["detail"]
    assert client.get("/api/portfolio/year?of=2027").status_code == 422
    portfolio.add([trade("BBB", price=50.0)])
    del now["BBB"]
    with pytest.raises(market.DataUnavailable, match="BBB"):
        year.view(2026)


def test_a_random_life_adds_up(now):
    import random

    rng, held, trades = random.Random(9), 0, []
    now["AAA"] = rising(100.0, 90.0)
    for d in DAYS[5:-5:17]:
        side = "sell" if held > 5 and rng.random() < 0.4 else "buy"
        n = rng.randint(1, 5)
        held += n if side == "buy" else -n
        trades.append(trade(day=str(d.date()), side=side, shares=n, price=rng.uniform(80, 120), fee=1.0))
    portfolio.add(trades)
    years = [year.view(y) for y in (2024, 2025, 2026)]
    assert sum(y["gain"] for y in years) == pytest.approx(portfolio.view()["total"]["gain"])
    assert date.fromisoformat(years[2]["until"]) == date(2026, 6, 30)
