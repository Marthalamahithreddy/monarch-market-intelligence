from datetime import date, datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import main, market, portfolio, practice, watchlist
from app.portfolio import BadTrade

WED = date(2026, 6, 10)


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=market.NY)


class World:
    """A clock, and prices by the minute. Each stock's price is a function of the time."""

    def __init__(self):
        self.now = at("2026-06-10 10:00")
        self.price = {"AAA": lambda t: 100.0, "SPY": lambda t: 500.0}
        self.events: dict[str, dict] = {}  # splits and dividends
        self.lag = timedelta(seconds=5)
        self.back = 200  # days of history
        self.kind, self.currency = "EQUITY", "USD"

    def _split(self, symbol: str, day: date) -> float:
        splits = self.events.get(symbol, {}).get("Stock Splits", {})
        factor = 1.0
        for d, ratio in splits.items():
            # Yahoo only knows a split once it has happened.
            if day < date.fromisoformat(d) <= self.now.date():
                factor *= ratio
        return factor

    def last(self) -> datetime:
        """The last moment of trading up to now."""
        t = self.now - self.lag
        while not market.is_open(t):
            hours = market.session(t.date())
            if hours and t >= hours[1]:
                return hours[1]
            t = at(f"{t.date() - timedelta(days=1)} 23:59")
        return t

    def live(self, symbol):
        if symbol not in self.price:
            raise market.DataUnavailable("No live price.")
        t = self.last()
        before = market.session(t.date())[0] - timedelta(days=1)
        while not market.session(before.date()):
            before -= timedelta(days=1)
        previous = self.price[symbol](market.session(before.date())[1]) / self._split(symbol, before.date())
        return {"price": self.price[symbol](t), "price_time": t.timestamp(), "previous": previous} | {
            "kind": self.kind,
            "currency": self.currency,
            "place": "America/New_York",
        }

    def bars(self, symbol, since, minutes):
        if (self.now.date() - since).days > (7 if minutes == 1 else 59):  # as far back as Yahoo goes
            return pd.DataFrame(columns=["Open", "High", "Low"])
        end = self.now if minutes == 1 else min(self.now, at(f"{since} 23:59"))
        rows, day = {}, since
        while day <= end.date():
            hours = market.session(day)
            t = hours and hours[0]
            while hours and t < hours[1] and t <= end:
                shown = [
                    self.price[symbol](t + timedelta(minutes=m)) / self._split(symbol, day) for m in range(minutes)
                ]
                rows[pd.Timestamp(t)] = {"Open": shown[0], "High": max(shown), "Low": min(shown)}
                t += timedelta(minutes=minutes)
            day += timedelta(days=1)
        return pd.DataFrame.from_dict(rows, orient="index", columns=["Open", "High", "Low"])

    def daily(self, symbol, years, adjusted):
        if symbol not in self.price:
            raise market.DataUnavailable("No history.")
        rows = {}
        for day in pd.bdate_range(self.now.date() - timedelta(days=self.back), self.now.date()):
            hours = market.session(day.date())
            if not hours or hours[0] > self.now:
                continue
            prices = [self.price[symbol](hours[0] + timedelta(minutes=30 * i)) for i in range(13)]
            prices.append(self.price[symbol](min(hours[1], self.now)))
            f = self._split(symbol, day.date())
            row = {"Open": prices[0] / f, "High": max(prices) / f, "Low": min(prices) / f, "Close": prices[-1] / f}
            for name in ("Stock Splits", "Dividends"):
                row[name] = self.events.get(symbol, {}).get(name, {}).get(str(day.date()), 0.0)
            rows[day] = row
        return pd.DataFrame.from_dict(rows, orient="index")

    def quote(self, symbol):
        q = self.live(symbol)
        change = 100 * (q["price"] / q["previous"] - 1)
        return {"name": symbol, "price": q["price"], "price_time": q["price_time"], "change_pct": change} | {
            "market_cap": 1e12,
            "price_source": "test",
            "old": False,
        }


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World()
    monkeypatch.setattr(practice, "DB", tmp_path / "practice.db")
    monkeypatch.setattr(portfolio, "DB", tmp_path / "portfolio.db")
    monkeypatch.setattr(practice, "_now", lambda: w.now)
    monkeypatch.setattr(practice, "_gap_of", lambda s: 0.0)
    monkeypatch.setattr(market, "live", w.live)
    monkeypatch.setattr(market, "bars", w.bars)
    monkeypatch.setattr(market, "daily", w.daily)
    monkeypatch.setattr(watchlist, "latest_quote", w.quote)
    monkeypatch.setattr(market, "profile", lambda s: {"sector": "Tech", "market_cap": 1e12})
    return w


def buy(symbol="AAA", shares=None, dollars=None, limit=None):
    return practice.place(symbol, "buy", shares, dollars, limit)


def sell(shares, symbol="AAA", limit=None):
    return practice.place(symbol, "sell", shares, None, limit)


def test_an_order_in_open_hours_trades_at_once(world):
    practice.start(10_000)
    order = buy(shares=10)
    assert (order["status"], order["price"], order["filled"]) == ("filled", 100, 10)
    out = practice.view()
    assert (out["cash"], out["total"]["value"], out["total"]["gain"]) == (9000, 10_000, 0)
    assert out["holdings"][0]["weight"] == 10
    assert out["sectors"] == [{"name": "Cash", "weight": 90}, {"name": "Tech", "weight": 10}]


def test_the_gap_between_buying_and_selling_costs_money(world, monkeypatch):
    monkeypatch.setattr(practice, "_gap_of", lambda s: 0.002)
    practice.start(10_000)
    assert buy(shares=10)["price"] == 100.2
    assert sell(10)["price"] == 99.8
    out = practice.view()
    assert out["cash"] == pytest.approx(9996)
    assert out["total"]["day_change"] == pytest.approx(-4)
    assert out["sold"][0]["gain"] == pytest.approx(-4)


def test_half_the_gap_depends_on_the_size():
    assert practice.half_gap(4e12, False) < practice.half_gap(5e9, False) < practice.half_gap(None, False)
    assert practice.half_gap(None, True) == practice.half_gap(4e12, False)
    assert practice.deal(0.5, "buy", 0.002) == 0.501


def test_dollars_buy_part_of_a_share(world):
    world.price["AAA"] = lambda t: 300.0
    practice.start(1000)
    assert buy(dollars=100)["filled"] == pytest.approx(1 / 3)
    assert buy(dollars=900)["status"] == "filled"  # exactly what is left
    assert practice.view()["cash"] == pytest.approx(0)


def test_an_evening_order_gets_the_next_opening_price_not_the_one_seen(world):
    world.now = at("2026-06-10 20:00")
    world.price["AAA"] = lambda t: (
        100.0 if t < at("2026-06-11 00:00") else 107.0 if t < at("2026-06-11 09:31") else 90.0
    )
    practice.start(10_000)
    assert buy(shares=10)["status"] == "waiting"
    out = practice.view()
    assert (out["cash"], out["free"], out["holdings"]) == (10_000, 9000, [])
    world.now = at("2026-06-11 15:00")  # the app was closed all morning
    (trade,) = practice.view()["trades"]
    assert (trade["price"], trade["day"]) == (107, "2026-06-11")


@pytest.mark.parametrize("opened", ["2026-06-15 11:00", "2026-07-20 11:00", "2026-09-30 11:00"])
def test_a_weekend_order_gets_mondays_opening_however_late_the_app_is_opened(world, opened):
    world.now = at("2026-06-13 12:00")
    world.price["AAA"] = lambda t: (
        100.0 if t < at("2026-06-14 00:00") else 103.0 if t < at("2026-06-15 09:40") else 50.0
    )
    practice.start(10_000)
    buy(shares=10)
    world.now = at(opened)
    (trade,) = practice.view()["trades"]
    assert (trade["price"], trade["day"]) == (103, "2026-06-15")


def test_an_order_before_the_opening_trades_the_same_day(world):
    world.now = at("2026-06-10 08:00")
    practice.start(10_000)
    buy(shares=1)
    for later in ("2026-06-10 09:31", "2026-08-10 09:31"):
        world.now = at(later)
        assert practice.view()["trades"][0]["day"] == "2026-06-10"


def test_an_old_price_is_not_used(world):
    """A thinly traded stock last traded at 10:00. The order waits for the next trade, whatever it is."""
    world.lag = timedelta(minutes=8)
    world.price["AAA"] = lambda t: 100.0 if t <= at("2026-06-10 10:08") else 104.0
    world.now = at("2026-06-10 10:08:30")
    practice.start(10_000)
    assert buy(shares=1)["status"] == "waiting"
    world.now = at("2026-06-10 10:12")
    assert practice.view()["trades"][0]["price"] == 104


def dip(t):
    """100, except for a dip to 95 on Friday at noon."""
    return 95.0 if at("2026-06-12 12:00") <= t < at("2026-06-12 12:05") else 100.0


@pytest.mark.parametrize("opened", ["2026-06-12 13:00", "2026-06-29 10:00"])
def test_a_limit_trades_only_when_the_price_passes_it(world, monkeypatch, opened):
    monkeypatch.setattr(practice, "_gap_of", lambda s: 0.0001)
    world.price["AAA"] = dip
    practice.start(10_000)
    assert buy(shares=10, limit=95.5)["status"] == "waiting"
    assert buy(shares=10, limit=95.0)["status"] == "waiting"
    world.now = at("2026-06-11 13:00")
    assert len(practice.view()["waiting"]) == 2
    world.now = at(opened)
    out = practice.view()
    # Touching $95 is not enough, because others would be ahead in the queue.
    assert [o["limit_price"] for o in out["waiting"]] == [95.0]
    assert out["trades"][0]["day"] == "2026-06-12"
    assert 95 <= out["trades"][0]["price"] <= 95.5


def test_a_limit_that_the_price_already_meets_gets_the_better_price(world):
    practice.start(10_000)
    assert buy(shares=1, limit=120)["price"] == 100
    assert sell(1, limit=80)["price"] == 100


def test_a_limit_on_a_sale_and_a_jump_over_it(world):
    world.price["AAA"] = lambda t: 100.0 if t < at("2026-06-11 00:00") else 130.0
    practice.start(10_000)
    buy(shares=10)
    assert sell(10, limit=110)["status"] == "waiting"
    world.now = at("2026-06-11 09:35")
    assert practice.view()["trades"][0]["price"] == 130  # it opened above, and a seller gets that


def test_a_limit_ends_after_90_days(world):
    practice.start(10_000)
    buy(shares=1, limit=50)
    world.now = at("2026-09-05 12:00")
    assert len(practice.view()["waiting"]) == 1
    world.now = at("2026-09-10 12:00")
    out = practice.view()
    assert out["waiting"] == [] and "90 days" in out["failed"][0]["reason"]
    assert out["free"] == 10_000


def test_a_limit_reached_in_its_last_days_trades_even_if_the_app_is_opened_months_later(world):
    dip = date(2026, 9, 4)  # day 86 of 90
    world.price["AAA"] = lambda t: 80.0 if t.date() == dip else 100.0
    practice.start(10_000)
    buy(shares=1, limit=90)
    world.now = at("2026-10-20 12:00")
    order = practice.view()["trades"][0]
    assert (order["day"], order["price"]) == ("2026-09-04", 80)


def test_money_and_shares_cannot_be_used_twice(world):
    practice.start(1000)
    buy(shares=5)
    buy(shares=4, limit=90)  # holds back $360 of the $500 left
    with pytest.raises(BadTrade, match=r"\$140.00 to spend"):
        buy(dollars=141)
    sell(3, limit=200)
    with pytest.raises(BadTrade, match="You have 2 AAA"):
        sell(3)
    with pytest.raises(BadTrade, match="own no SPY"):
        sell(1, "SPY")


def test_an_order_the_money_no_longer_covers_is_refused(world):
    world.now = at("2026-06-10 20:00")
    world.price["AAA"] = lambda t: 100.0 if t < at("2026-06-11 00:00") else 120.0
    practice.start(1000)
    buy(shares=9)
    world.now = at("2026-06-11 10:00")
    out = practice.view()
    assert out["trades"] == [] and out["cash"] == 1000
    assert out["failed"][0]["reason"] == "It came to $1,080.00, and you had $1,000.00."


def test_a_sale_pays_for_a_later_purchase_in_the_same_catch_up(world):
    practice.start(1000)
    buy(shares=10)
    world.price["AAA"] = dip
    world.price["BBB"] = lambda t: 50.0
    world.now = at("2026-06-11 10:00")
    sell(10)
    assert buy("BBB", shares=20)["status"] == "filled"
    assert practice.view()["cash"] == pytest.approx(0)


def test_orders_can_be_cancelled_until_they_trade(world):
    practice.start(1000)
    waiting = buy(shares=1, limit=50)
    assert practice.cancel(waiting["id"]) is True
    assert practice.cancel(waiting["id"]) is False
    assert practice.cancel(buy(shares=1)["id"]) is False
    assert practice.view()["free"] == 900


def test_dividends_are_paid_in_cash(world):
    practice.start(10_000)
    buy(shares=10)
    world.events["AAA"] = {"Dividends": {"2026-06-10": 5.0, "2026-06-15": 1.5}}
    world.now = at("2026-06-16 12:00")
    out = practice.view()
    assert out["cash"] == pytest.approx(9015)  # the first one goes to whoever held it the day before
    assert out["total"]["dividends"] == pytest.approx(15)
    assert out["total"]["gain"] == pytest.approx(15)


def test_a_split_changes_nothing_but_the_number_of_shares(world):
    world.events["AAA"] = {"Stock Splits": {"2026-06-15": 4.0}}
    world.price["AAA"] = lambda t: 100.0 if t < at("2026-06-15 00:00") else 25.0
    practice.start(10_000)
    buy(shares=10)
    world.now = at("2026-06-16 12:00")
    out = practice.view()
    assert (out["holdings"][0]["shares"], out["total"]["value"]) == (40, 10_000)
    assert sell(40)["status"] == "filled"
    assert practice.view()["cash"] == pytest.approx(10_000)


def test_a_waiting_limit_is_adjusted_for_a_split(world):
    world.events["AAA"] = {"Stock Splits": {"2026-06-15": 4.0}}
    world.price["AAA"] = lambda t: 100.0 if t < at("2026-06-15 00:00") else 25.0 if t < at("2026-06-16 11:00") else 22.0
    practice.start(10_000)
    buy(shares=10, limit=90)
    world.now = at("2026-06-15 15:00")
    assert len(practice.view()["waiting"]) == 1  # $25 is $100 in the old shares, not below $90
    world.now = at("2026-06-16 12:00")
    out = practice.view()
    assert (out["trades"][0]["shares"], out["trades"][0]["price"]) == (40, 22)
    assert out["total"]["value"] == pytest.approx(10_000)


def test_a_spin_off_is_paid_in_cash(world):
    world.events["AAA"] = {"Stock Splits": {"2026-06-15": 1.281}}
    world.price["AAA"] = lambda t: 128.1 if t < at("2026-06-15 00:00") else 100.0
    practice.start(10_000)
    buy(shares=10)
    world.now = at("2026-06-16 12:00")
    out = practice.view()
    assert out["holdings"][0]["shares"] == 10
    assert out["cash"] == pytest.approx(10_000 - 1281 + 281)
    assert out["total"]["gain"] == pytest.approx(0)
    assert "$281.00 in cash" in out["notes"][0]


def test_the_fund_starts_with_the_same_money_at_the_same_moment(world):
    world.price["SPY"] = lambda t: 500.0 if t < at("2026-06-10 12:00") else 550.0
    practice.start(10_000)
    assert practice.view()["market"]["value"] == pytest.approx(10_000)
    world.now = at("2026-06-12 12:00")
    out = practice.view()
    assert out["market"]["value"] == pytest.approx(11_000)
    assert [(p["value"], p["market"]) for p in out["curve"]] == [(10_000, 11_000)] * 3


def test_the_curve_ends_at_the_value_shown(world):
    world.price["AAA"] = lambda t: 100.0 + (t.date() - WED).days
    practice.start(10_000)
    buy(shares=50)
    world.now = at("2026-06-12 15:00")
    sell(20)
    out = practice.view()
    assert [p["value"] for p in out["curve"]] == [10_000, 10_050, 10_100]
    assert out["curve"][-1]["value"] == pytest.approx(out["total"]["value"])
    assert out["total"]["day_change"] == pytest.approx(50)


def test_an_account_started_on_a_weekend(world):
    world.now = at("2026-06-13 12:00")
    practice.start(5000)
    out = practice.view()
    assert (out["open"], out["opens"][:16], out["curve"]) == (False, "2026-06-15T09:30", [])
    assert out["market"]["value"] == pytest.approx(5000)
    assert out["total"]["day_change"] == 0


def test_buying_again_after_selling_on_the_same_day_keeps_the_order(world):
    world.price["AAA"] = lambda t: 100.0 if t < at("2026-06-10 11:00") else 120.0
    practice.start(10_000)
    buy(shares=10)
    world.now = at("2026-06-10 12:00")
    sell(10)
    buy(shares=10)
    assert practice.view()["holdings"][0]["average_cost"] == pytest.approx(120)


def test_only_us_stocks_and_funds(world):
    practice.start(1000)
    world.kind = "CRYPTOCURRENCY"
    with pytest.raises(BadTrade, match="not a US-listed"):
        buy(shares=1)
    world.kind, world.currency = "EQUITY", "GBp"
    with pytest.raises(BadTrade, match="not a US-listed"):
        buy(shares=1)


@pytest.mark.parametrize(
    "bad",
    [{}, {"shares": 1, "dollars": 5}, {"dollars": 0.5}, {"shares": -1}, {"dollars": 50, "limit": 5}, {"shares": 0}],
)
def test_orders_that_make_no_sense(world, bad):
    practice.start(1000)
    with pytest.raises(BadTrade):
        buy(**bad)
    assert practice.orders() == []


def test_a_stock_without_a_price_does_not_lose_the_money(world):
    practice.start(1000)
    buy(shares=5)
    del world.price["AAA"]
    out = practice.view()
    assert out["total"] is None and out["cash"] == 500
    assert "AAA" in out["notes"][0]


def test_a_failed_source_leaves_the_order_waiting(world, monkeypatch):
    world.now = at("2026-06-10 20:00")
    practice.start(1000)
    buy(shares=1)
    world.now = at("2026-06-11 10:00")
    monkeypatch.setattr(market, "bars", lambda *_: 1 / 0)
    assert len(practice.view()["waiting"]) == 1
    monkeypatch.setattr(market, "bars", world.bars)
    assert len(practice.view()["trades"]) == 1


def test_it_never_touches_the_real_trades(world):
    client = TestClient(main.app)
    assert client.get("/api/practice").json() == {"started": None}
    assert client.post("/api/practice", json={"cash": 50}).status_code == 422
    assert client.post("/api/practice", json={"cash": 5000}).status_code == 204
    assert client.post("/api/practice", json={"cash": 5000}).status_code == 422  # one at a time
    order = client.post("/api/practice/orders", json={"symbol": "aaa", "side": "buy", "shares": 2})
    assert (order.status_code, order.json()["status"]) == (201, "filled")
    assert client.get("/api/practice/ticket/AAA").json()["owned"] == 2
    assert client.delete(f"/api/practice/orders/{order.json()['id']}").status_code == 409
    assert portfolio.saved() == [] and client.get("/api/portfolio").json()["trades"] == []
    assert client.delete("/api/practice").status_code == 204
    assert client.get("/api/practice").json() == {"started": None}


def test_the_copy_is_a_csv_file(world):
    portfolio.add([portfolio.tidy({"symbol": "AAA", "day": WED, "side": "buy", "shares": 1, "price": 100, "fee": 0})])
    response = TestClient(main.app).get("/api/portfolio/copy")
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.text == "date,symbol,side,shares,price,fee\n2026-06-10,AAA,buy,1.0,100.0,0.0\n"
