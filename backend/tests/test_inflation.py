import os
import random
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from test_portfolio import DAYS, bars, trade, world  # noqa: F401
from test_year import now, rising  # noqa: F401

from app import accounts, feeds, inflation, market, portfolio, year
from app.main import app

client = TestClient(app)


def table(value=lambda n: 100.0 * 1.002**n, last="2026-05", without=()):
    """What the government's service sends for some years. `n` counts the months from January 2020."""

    def get(first, final):
        rows = []
        for y in range(first, final + 1):
            for m in range(1, 13):
                month = f"{y}-{m:02d}"
                shown = "-" if month in without else str(value((y - 2020) * 12 + m - 1))
                if month <= last:
                    rows.insert(0, {"year": str(y), "period": f"M{m:02d}", "value": shown})
            rows.append({"year": str(y), "period": "M13", "value": "1.0"})  # the average of the year
        return {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [{"data": rows}]}}

    return get


@pytest.fixture
def prices(monkeypatch):
    """Prices that rise by 0.2% a month. A test can put another table in their place."""

    def put(get):
        monkeypatch.setattr(inflation, "_get", get)
        (feeds.SAVED / "inflation.json").unlink(missing_ok=True)
        inflation.months.clear()

    put(table())
    return put


def test_a_month_nobody_measured_is_bridged(prices):
    prices(table(lambda n: 1000.0 + n, without=("2025-10",)))
    assert "2025-10" not in inflation.months()
    worth, until = inflation.into_money_of(date(2026, 5, 15))
    # 1,069 was never published for October, and lies halfway between its neighbours.
    assert worth(date(2025, 10, 15)) == pytest.approx(1076 / 1069, rel=1e-4) and until == "2026-05"


def test_days_after_the_last_figure_count_as_flat(prices):
    worth, until = inflation.into_money_of(date(2026, 6, 30))
    assert worth(date(2026, 5, 15)) == worth(date(2026, 6, 20)) == 1 and until == "2026-05"
    assert worth(date(2025, 5, 15)) == pytest.approx(1.002**12)
    worth, until = inflation.into_money_of(date(2025, 12, 31))
    assert worth(date(2025, 12, 31)) == 1 and until == "2025-12"


def test_a_refusal_is_not_read_as_figures():
    refused = {"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold reached"], "Results": {}}
    empty = {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"data": []}]}}
    for answer in (refused, empty, {}):
        with pytest.raises(market.DataUnavailable):
            inflation.read(answer)


def test_everyone_asks_for_the_same_years(prices, monkeypatch):
    asked, get = [], table()
    monkeypatch.setattr(inflation, "_get", lambda *years: asked.append(years) or get(*years))
    for this, wanted in ((2026, [(2017, 2026)]), (2027, [(2017, 2017), (2018, 2027)])):

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None, this=this):
                return datetime(this, 3, 1, tzinfo=tz)

        monkeypatch.setattr(inflation, "datetime", Clock)
        asked.clear()
        inflation._fetch()
        assert sorted(asked) == wanted


def test_the_old_figures_that_come_with_the_app_are_whole():
    old = inflation._old()
    assert len(old) == 91 * 12 and min(old) == "1926-01" and max(old) == "2016-12"
    # Known figures: the bottom of the Depression, and the end of 1979 and 2016.
    assert (old["1933-04"], old["1979-12"], old["2016-12"]) == (12.6, 76.7, 241.432)
    assert all(0.97 < b / a < 1.07 for a, b in zip(list(old.values()), list(old.values())[1:], strict=False))


def test_a_copy_is_used_for_a_day_and_when_the_source_is_down(prices, monkeypatch):
    first = inflation.months()

    def down(*_):
        raise OSError("down")

    monkeypatch.setattr(inflation, "_get", down)
    inflation.months.clear()
    assert inflation.months() == first and not [f for f in feeds.status() if f["failed_at"]]
    path = feeds.SAVED / "inflation.json"
    os.utime(path, (1, 1))
    inflation.months.clear()
    assert inflation.months() == first and [f for f in feeds.status() if f["failed_at"]]


def test_a_gain_that_only_kept_up_with_prices_is_none(now, prices, monkeypatch):  # noqa: F811
    monkeypatch.setattr(portfolio, "datetime", year.datetime)
    now["AAA"] = bars(110.0)
    prices(table(lambda n: 100.0 if n <= 60 else 110.0))  # up by a tenth after January 2025
    portfolio.add([trade(shares=10, price=100.0)])
    plain, out = portfolio.view(), portfolio.view(real=True)
    assert plain["total"]["gain"] == pytest.approx(100) and plain["inflation"] is None
    assert out["total"]["gain"] == pytest.approx(0, abs=1e-6) and out["total"]["yearly"] == pytest.approx(0, abs=1e-6)
    assert out["total"]["value"] == plain["total"]["value"] == 1100
    assert out["holdings"][0]["gain_pct"] == pytest.approx(0, abs=1e-6)
    assert out["holdings"][0]["average_cost"] == 100  # as it was paid
    assert out["inflation"] == {"rose": pytest.approx(10), "cost": pytest.approx(100), "until": "2026-05"}
    # The line starts higher, because those dollars bought more, and ends at the same value.
    assert out["curve"][0]["value"] == pytest.approx(1.1 * plain["curve"][0]["value"], abs=0.01)
    assert out["curve"][-1] == plain["curve"][-1]
    assert out["market"]["value"] == plain["market"]["value"]
    assert out["market"]["yearly"] < plain["market"]["yearly"]


def test_accounts_and_holdings_still_add_up(now, prices):  # noqa: F811
    now["AAA"] = bars(130.0, dividends={"2025-06-02": 1.0})
    now["BBB"] = bars(40.0)
    other = accounts.add("Broker", "", False)
    portfolio.add([trade(day="2024-02-01"), trade(day="2025-09-01", side="sell", shares=4, price=120.0, fee=2.0)])
    portfolio.add([trade("BBB", day="2025-03-03", price=50.0)], other)
    out = client.get("/api/portfolio?real=true").json()
    total = out["total"]["gain"]
    assert sum(p["gain"] for p in out["parts"]) == pytest.approx(total)
    assert sum(h["gain"] for h in out["holdings"]) == pytest.approx(total)
    plain = client.get("/api/portfolio").json()
    assert plain["total"]["gain"] - total == pytest.approx(out["inflation"]["cost"])
    assert out["total"]["dividends"] > plain["total"]["dividends"]  # paid in dollars that bought more


def test_a_year_adds_up_in_the_money_of_its_last_day(now, prices):  # noqa: F811
    rng, held, trades = random.Random(4), 0, []
    now["AAA"] = rising(100.0, 120.0)
    for d in DAYS[5:-5:17]:
        side = "sell" if held > 5 and rng.random() < 0.4 else "buy"
        n = rng.randint(1, 5)
        held += n if side == "buy" else -n
        trades.append(trade(day=str(d.date()), side=side, shares=n, price=rng.uniform(80, 120), fee=1.0))
    portfolio.add(trades)
    for y in (2024, 2025, 2026):
        plain, out = year.view(y), year.view(y, real=True)
        parts = out["end"] - out["start"] - out["bought"] + out["sold"] + out["dividends"] - out["fees"]
        assert out["gain"] == pytest.approx(parts)
        assert out["end"] == plain["end"] and out["sales"] == plain["sales"] and out["realised"] == plain["realised"]
        assert plain["gain"] - out["gain"] == pytest.approx(out["inflation"]["cost"])
        assert out["gain"] < plain["gain"] and plain["inflation"] is None
    assert year.view(2025, real=True)["inflation"]["rose"] == pytest.approx(100 * (1.002**12 - 1), rel=0.01)


def test_the_fund_loses_the_same_to_inflation(now, prices):  # noqa: F811
    now["SPY"] = rising(400.0, 440.0)
    now["AAA"] = rising(100.0, 110.0)
    portfolio.add([trade(shares=10)])
    out = year.view(2026, real=True)
    assert out["market"]["gain"] == pytest.approx(out["gain"]) and out["gain"] < 100


def test_a_new_year_without_a_figure_says_so(now, prices):  # noqa: F811
    prices(table(last="2025-12"))
    portfolio.add([trade()])
    assert year.view(2026, real=True)["inflation"]["rose"] is None
    assert year.view(2025, real=True)["inflation"]["rose"] > 0


def test_without_figures_nothing_is_changed_and_the_page_says_so(now):  # noqa: F811
    portfolio.add([trade(price=90.0)])
    out = client.get("/api/portfolio?real=true").json()
    assert out["inflation"] is None and out["notes"] == [inflation.MISSING] and out["total"]["gain"] == 100
    out = client.get("/api/portfolio/year?real=true").json()
    assert out["inflation"] is None and out["note"] == inflation.MISSING


def test_nothing_is_asked_for_until_the_user_wants_it(now, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(inflation, "_get", lambda *years: asked.append(1) or table()(*years))
    portfolio.add([trade()])
    client.get("/api/portfolio")
    client.get("/api/portfolio/year")
    assert not asked
    client.get("/api/portfolio?real=true")
    once = len(asked)  # one request for every ten years since 2017
    client.get("/api/portfolio/year?real=true")
    assert once and len(asked) == once
