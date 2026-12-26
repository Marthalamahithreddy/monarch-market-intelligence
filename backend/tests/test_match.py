import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_portfolio import DAYS, bars, trade, world  # noqa: F401
from test_regular import today  # noqa: F401

from app import accounts, backup, market, match, portfolio, regular
from app.main import app

client = TestClient(app)
# A dividend of 1% of the price every quarter, on the ex-dividend days.
QUARTERS = {d: 1.0 for d in ("2025-02-10", "2025-05-12", "2025-08-11", "2025-11-10", "2026-02-09", "2026-05-11")}


def check(account=1, **shown) -> dict:
    """What MMI says about one stock or several. Shares are typed as text, as on the page."""
    lines = [{"symbol": s, "shares": n} for s, n in shown.items()]
    out = client.post("/api/portfolio/match", json={"account": account, "shown": lines})
    assert out.status_code == 200, out.text
    return {m["symbol"]: m for m in out.json()}


def kinds(found: dict) -> list[tuple]:
    return [(w["kind"], w["fits"]) for w in found["why"]]


def reinvest(days=None, **new):
    plan = {"symbol": "AAA", "every": "dividend", "since": "2025-01-15"} | new
    found = client.post("/api/portfolio/regular/look", json=plan).json()
    days = [t["day"] for t in found["trades"] if t["add"]] if days is None else days
    return found, client.post("/api/portfolio/regular", json=plan | {"days": days})


# --- Dividends put back into the stock ----------------------------------------------------------------


def test_each_dividend_buys_shares_that_earn_the_next_one(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    found, saved = reinvest()
    rows = found["trades"]
    assert [t["shares"] for t in rows] == pytest.approx([1.01**n for n in range(6)], abs=1e-5)
    assert rows[0]["day"] == "2025-03-03"  # 20 days after the ex-dividend day is a Sunday
    assert all(t["price"] == pytest.approx(100, abs=0.001) for t in rows)
    assert saved.status_code == 204
    held = portfolio.view()["holdings"][0]
    assert held["shares"] == pytest.approx(100 * 1.01**6, abs=1e-4)
    # What was paid out went back in, so the gain is the dividends and nothing is counted twice.
    assert held["gain"] == pytest.approx(held["dividends"]) == pytest.approx(100 * (100 * 1.01**6 - 100), abs=0.01)


def test_the_payment_day_follows_the_latest_dividend(world, monkeypatch):  # noqa: F811
    world["AAA"] = bars(dividends={"2025-02-10": 1.0})
    portfolio.add([trade()])
    for profile, day in (({"days_to_pay": 3}, "2025-02-13"), ({"fund": True}, "2025-02-14"), ({}, "2025-03-03")):
        monkeypatch.setattr(market, "profile", lambda _, p=profile: p)
        assert reinvest([])[0]["trades"][0]["day"] == day


@pytest.mark.parametrize(
    ("ex", "paid", "days"), [(0, 5 * 86400, None), (86400, 4 * 86400, 3), (9e6, 86400, None), (86400, None, None)]
)
def test_days_of_different_dividends_are_not_put_together(ex, paid, days):
    assert market.days_to_pay(ex, paid) == days


def test_reinvested_shares_are_those_of_the_day_when_a_split_came_later(world):  # noqa: F811
    world["AAA"] = bars(25.0, splits={"2025-06-10": 4.0}, dividends={"2025-02-10": 0.25, "2025-08-11": 0.25})
    portfolio.add([trade(shares=100, price=100)])
    before, after = reinvest()[0]["trades"]
    assert (before["shares"], before["price"]) == (pytest.approx(1), pytest.approx(100))
    assert (after["shares"], after["price"]) == (pytest.approx(4.04), pytest.approx(25))
    assert portfolio.view()["holdings"][0]["shares"] == pytest.approx(408.04)


def test_dividends_that_were_reinvested_already_are_not_added_twice(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    # From the broker's file: another day and price, for the same dividend.
    portfolio.add([trade(day="2025-02-27", shares=1.0101, price=99.0)])
    rows = reinvest([])[0]["trades"]
    assert [t["add"] for t in rows] == [False] + [True] * 5 and rows[0]["kind"] == "near"
    assert rows[1]["shares"] == pytest.approx(1.010101, abs=1e-5)  # the saved shares earn the next dividend once
    reinvest()
    assert not any(t["add"] for t in reinvest([])[0]["trades"])
    assert len(portfolio.saved()) == 7


def test_only_dividends_since_the_shares_held_now_came_in(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100), trade(day="2025-07-01", side="sell", shares=100)])
    out = client.post("/api/portfolio/regular/look", json={"symbol": "AAA", "every": "dividend", "since": "2025-01-15"})
    assert out.status_code == 422 and "own no AAA" in out.json()["detail"]
    portfolio.add([trade(day="2025-10-01", shares=10)])
    found = reinvest([])[0]
    assert len(found["trades"]) == 3 and found["trades"][0]["shares"] == pytest.approx(0.1)
    assert "just before Oct 1, 2025" in found["problems"][0]


def test_a_dividend_is_asked_about_after_it_is_paid(world, today):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    today("2026-02-20")  # the one of February 9 is not paid yet
    assert reinvest()[1].status_code == 204
    (plan,) = client.get("/api/portfolio/regular").json()
    assert plan["every"] == "dividend" and plan["next"] is None and plan["due"] == [] and len(portfolio.saved()) == 5
    today("2026-06-30")
    (plan,) = client.get("/api/portfolio/regular").json()
    assert [t["day"] for t in plan["due"]] == ["2026-03-02", "2026-06-01"]
    path = f"/api/portfolio/regular/{plan['id']}"
    assert client.put(path, json={"until": "2026-03-02", "bought": False}).status_code == 204
    # The one left out bought nothing, so it earns nothing.
    (due,) = client.get("/api/portfolio/regular").json()[0]["due"]
    assert due["shares"] == pytest.approx(1.01**4, abs=1e-5)
    client.put(path, json={"until": "2026-06-01", "bought": True})
    assert client.get("/api/portfolio/regular").json()[0]["due"] == [] and len(portfolio.saved()) == 6


@pytest.mark.parametrize("wrong", [{"symbol": "BTC-USD"}, {"symbol": "BBB"}, {"account": 9}, {"since": "2090-01-01"}])
def test_dividends_that_cannot_be_reinvested_are_refused(wrong):
    portfolio.add([trade()])
    plan = {"symbol": "AAA", "every": "dividend", "since": "2025-01-15", "days": []} | wrong
    assert client.post("/api/portfolio/regular", json=plan).status_code == 422 and regular.saved() == []


# --- The comparison ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "state"),
    [("12.3456", "same"), ("12.35", "same"), ("12.34", "same"), ("12.3", "less"), ("12", "less"), ("12.36", "more")],
)
def test_as_many_digits_count_as_the_broker_shows(typed, state):
    portfolio.add([trade(shares=12.3456)])
    assert check(AAA=typed)["AAA"]["state"] == state


def test_what_an_account_holds_is_listed():
    roth = accounts.add("Roth", "", True)
    portfolio.add([trade("BBB", shares=5, price=50), trade(shares=3), trade(day="2025-02-03", side="sell", shares=3)])
    portfolio.add([trade(shares=7)], roth)
    assert client.get("/api/portfolio/match?account=1").json() == [{"symbol": "BBB", "shares": 5}]
    assert client.get(f"/api/portfolio/match?account={roth}").json() == [{"symbol": "AAA", "shares": 7}]
    assert client.get("/api/portfolio/match?account=9").status_code == 422


def test_nothing_fits_so_a_trade_is_missing():
    portfolio.add([trade(shares=10), trade("BBB", shares=10, price=50)])
    found = check(AAA="13", BBB="0", SPY="2")
    assert kinds(found["AAA"]) == [("purchase", False)] and "3 shares is missing" in found["AAA"]["why"][0]["say"]
    assert kinds(found["BBB"]) == [("sale", False)] and "shows none" in found["BBB"]["why"][0]["say"]
    assert found["SPY"]["ours"] == 0 and kinds(found["SPY"]) == [("purchase", False)]


@pytest.mark.parametrize("price", [25.0, 100.0])
def test_trades_typed_with_todays_shares_are_found_and_corrected(world, price):  # noqa: F811
    world["AAA"] = bars(25.0, splits={"2025-06-10": 4.0})
    portfolio.add([trade(shares=40, price=price), trade(day="2025-07-01", shares=5, price=25)])
    found = check(AAA="45")["AAA"]
    assert found["ours"] == 165 and kinds(found) == [("split", True)] and "Jun 10, 2025" in found["why"][0]["say"]
    assert client.post("/api/portfolio/match/split", json={"trades": found["why"][0]["trades"]}).status_code == 204
    assert check(AAA="45")["AAA"]["state"] == "same"
    old = next(t for t in portfolio.saved() if t["day"] == "2025-01-15")
    assert (old["shares"], old["price"]) == (10, 100) and len(backup.copies()) == 1


def test_one_wrong_trade_among_right_ones_is_found(world):  # noqa: F811
    world["AAA"] = bars(25.0, splits={"2025-06-10": 4.0})
    portfolio.add([trade(shares=10, price=100), trade(day="2025-02-03", shares=8, price=25)])
    found = check(AAA="48")["AAA"]
    assert kinds(found) == [("split", True)] and "your trade on Feb 3, 2025" in found["why"][0]["say"]


def test_only_trades_from_before_a_split_can_be_corrected(world):  # noqa: F811
    portfolio.add([trade()])
    number = portfolio.saved()[0]["id"]
    for wrong in ([number], [number, 99]):
        assert client.post("/api/portfolio/match/split", json={"trades": wrong}).status_code == 422


def test_a_trade_saved_twice_is_found():
    portfolio.add([trade(shares=10), trade(day="2025-03-03", shares=4), trade(day="2025-03-04", shares=4)])
    found = check(AAA="14")["AAA"]
    assert kinds(found) == [("twice", True)] and "Mar 3, 2025 and Mar 4, 2025" in found["why"][0]["say"]
    client.delete(f"/api/portfolio/trades/{found['why'][0]['trades'][0]}")
    assert check(AAA="14")["AAA"]["state"] == "same"


def test_reinvested_dividends_are_found_and_made_to_agree(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    found = check(AAA="106.2")["AAA"]  # MMI itself comes to 106.152
    assert kinds(found) == [("reinvested", True)]
    why = found["why"][0]
    assert reinvest(since=why["since"], fit=why["shares"])[1].status_code == 204
    after = check(AAA="106.2")["AAA"]
    assert after["state"] == "same" and after["ours"] == pytest.approx(106.2, abs=1e-4)
    held = portfolio.view()["holdings"][0]
    assert held["dividends"] == pytest.approx(sum(t["shares"] * t["price"] for t in portfolio.saved()[1:]), abs=0.5)


def test_dividends_reinvested_since_a_later_day_are_found(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    found = check(AAA="103.03")["AAA"]
    assert kinds(found) == [("reinvested", True)] and found["why"][0]["since"] == "2025-11-30"
    # Half a dividend more than two of them: they may play a part, but do not fit.
    assert kinds(check(AAA="102.55")["AAA"]) == [("reinvested", False), ("purchase", False)]
    assert kinds(check(AAA="102")["AAA"]) == [("purchase", False)]  # dividends hardly ever buy whole shares
    assert kinds(check(AAA="120")["AAA"]) == [("reinvested", False), ("purchase", False)]


def test_a_little_left_over_by_a_plan_is_no_difference(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    reinvest()
    assert check(AAA="106.2000")["AAA"]["state"] == "close"
    assert check(AAA="107")["AAA"]["state"] == "more"


def test_purchases_that_wait_for_an_answer_are_named(world, today):  # noqa: F811
    portfolio.add([trade(shares=10)])
    today("2026-04-20")
    plan = {"symbol": "AAA", "amount": 200, "every": "month", "since": "2026-04-15"}
    client.post("/api/portfolio/regular", json=plan | {"days": ["2026-04-15"]})
    today("2026-06-30")
    found = check(AAA="16")["AAA"]
    assert (
        found["ours"] == 12 and kinds(found) == [("due", True)] and "2 purchases of 4 shares" in found["why"][0]["say"]
    )


def test_shares_in_another_account_are_named():
    roth = accounts.add("Roth", "", True)
    portfolio.add([trade(shares=10)])
    portfolio.add([trade(shares=6)], roth)
    assert kinds(check(AAA="16")["AAA"]) == [("account", True)]
    assert kinds(check(AAA="13")["AAA"]) == [("account", False), ("purchase", False)]
    assert check(roth, AAA="6")["AAA"]["state"] == "same"


def test_shares_from_a_spin_off_are_named(world):  # noqa: F811
    world["GE"] = bars(100.0, splits={"2024-04-02": 1.253})
    world["GEV"] = bars(100.0).loc["2024-04-02":]
    portfolio.add([trade("GE", day="2024-02-01", shares=10, price=125)])
    found = check(GE="10", GEV="2")
    assert found["GE"]["state"] == "same" and kinds(found["GEV"]) == [("spin-off", True)]


def test_a_part_of_a_share_paid_in_cash_is_named():
    portfolio.add([trade(shares=10.4)])
    assert kinds(check(AAA="10")["AAA"]) == [("sale", True)]


def test_a_ticker_without_prices_is_not_called_wrong_or_right():
    found = check(ZZZ="5")["ZZZ"]
    assert found["state"] == "unknown" and "Check the ticker" in found["why"][0]["say"]


@pytest.mark.parametrize("shown", [[("AAA", "")], [("AAA", "1"), ("aaa", "2")], [("SPAXX", "5")], [("AAA", "-1")]])
def test_lines_that_cannot_be_compared_are_refused(shown):
    lines = [{"symbol": s, "shares": n} for s, n in shown]
    assert client.post("/api/portfolio/match", json={"account": 1, "shown": lines}).status_code == 422


def test_comparing_saves_nothing(world):  # noqa: F811
    world["AAA"] = bars(dividends=QUARTERS)
    portfolio.add([trade(shares=100)])
    before = portfolio.saved()
    check(AAA="106.2", BBB="3", SPY="0")
    assert portfolio.saved() == before and regular.saved() == [] and backup.copies() == []


def test_a_cause_that_cannot_be_checked_does_not_stop_the_others(monkeypatch):
    portfolio.add([trade(shares=10)])
    monkeypatch.setattr(match.regular, "Reinvested", lambda *_: 1 / 0)
    assert kinds(check(AAA="13")["AAA"]) == [("purchase", False)]


def test_the_days_used_here_are_days_with_prices():
    assert all(pd.Timestamp(d) in DAYS for d in QUARTERS)
