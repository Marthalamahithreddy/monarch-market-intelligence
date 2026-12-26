import io
import zipfile
from contextlib import closing
from datetime import date

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_portfolio import trade, world  # noqa: F401

from app import accounts, backup, goals, inflation, market, own, past, portfolio
from app.main import app

client = TestClient(app)
MONTHS = [f"{y}-{m:02d}" for y in range(1926, 2027) for m in range(1, 13)][6:-2]


def century(stocks=None, cash=0.0, rise=0.0) -> past.Past:
    n = len(MONTHS)
    stocks = np.zeros(n) if stocks is None else np.broadcast_to(stocks, n)
    return past.Past(MONTHS, stocks, np.full(n, cash), 100 * (1 + rise) ** np.arange(n + 1))


@pytest.fixture
def known(monkeypatch):
    """Returns and prices that a test chooses. Random ones to begin with."""

    def put(value):
        monkeypatch.setattr(past, "past", lambda: value)

    put(century(np.random.default_rng(3).normal(0.008, 0.045, len(MONTHS)), 0.002, 0.002))
    monkeypatch.setattr(goals, "_today", lambda: date(2026, 12, 25))
    monkeypatch.setattr(inflation, "months", lambda: {"2026-01": 100.0, "2026-12": 100.0, "2028-12": 110.0})
    return put


@pytest.fixture
def later(monkeypatch):
    return lambda day: monkeypatch.setattr(goals, "_today", lambda: date.fromisoformat(day))


def goal(**new) -> dict:
    return (
        {"name": "House", "amount": 60_000, "until": "2032-06", "monthly": 500, "stocks": 60}
        | {
            "counts": "typed",
            "saved": 10_000,
        }
        | new
    )


def test_a_plan_without_any_return_is_what_was_put_in(known):
    known(century())
    out = goals.outcome(5_000, 24, 100, 1_000, 100)
    assert out["worst"] == out["poor"] == out["good"] == pytest.approx(3_400) and out["put_in"] == 3_400
    assert out["reached"] == 0 and goals.outcome(3_400, 24, 100, 1_000, 100)["reached"] == 100
    assert out["monthly"] == 167 and out["later"] == 40 and out["count_on"] == pytest.approx(3_400)


def test_rising_prices_shrink_what_is_added_later(known):
    known(century(rise=0.01))
    out = goals.outcome(1, 12, 100, 1_000, 100)
    assert out["middle"] == pytest.approx((1_000 + 1_200) / 1.01**12)


def test_every_start_is_lived_through_month_by_month(known):
    """The quick way gives what a plain walk through each stretch of the past gives."""
    of, rng = past.past(), np.random.default_rng(1)
    for _ in range(20):
        months, part, have, monthly = (
            rng.integers(1, 200),
            rng.integers(0, 101),
            rng.uniform(0, 9e4),
            rng.uniform(0, 900),
        )
        once, each = goals.Plans(part).of(months)
        start = rng.integers(0, len(once))
        money = have
        for k in range(start, start + months):
            money = (money + monthly) * (1 + part / 100 * of.stocks[k] + (1 - part / 100) * of.cash[k])
        money *= of.prices[start] / of.prices[start + months]
        assert have * once[start] + monthly * each[start] == pytest.approx(money)
        assert len(once) == len(of.months) - months + 1


def test_the_three_ways_really_reach_it(known):
    for amount, months, have, stocks in ((60_000, 66, 10_000, 60), (400_000, 240, 5_000, 100), (30_000, 30, 0, 0)):
        out = goals.outcome(amount, months, 100, have, stocks)
        assert out["reached"] < goals.SAFE
        more = goals.outcome(amount, months, out["monthly"], have, stocks)
        assert (
            more["reached"] >= goals.SAFE > goals.outcome(amount, months, out["monthly"] - 1, have, stocks)["reached"]
        )
        assert goals.outcome(out["count_on"], months, 100, have, stocks)["reached"] >= goals.SAFE
        if out["later"]:
            assert goals.outcome(amount, out["later"], 100, have, stocks)["reached"] >= goals.SAFE
            assert goals.outcome(amount, out["later"] - 1, 100, have, stocks)["reached"] < goals.SAFE


def test_the_lines_start_at_what_there_is_and_never_cross(known):
    out = goals.outcome(60_000, 300, 200, 10_000, 80)
    first, last = out["curve"][0], out["curve"][-1]
    assert first["poor"] == first["good"] == pytest.approx(10_000) and last["month"] == 300
    assert all(p["poor"] <= p["middle"] <= p["good"] for p in out["curve"]) and len(out["curve"]) <= 62
    assert out["worst"] <= out["poor"] and out["separate"] == 4


def test_a_goal_can_follow_an_account(world, known):  # noqa: F811
    ira = accounts.add("House fund", "", False)
    portfolio.add([trade(shares=10)])
    own.add({"kind": "cash", "name": "", "value": 3_000, "day": goals.datetime(2026, 1, 2).date(), "account": ira})
    own.add(
        {"kind": "property", "name": "Home", "value": 9e5, "day": goals.datetime(2026, 1, 2).date(), "account": ira}
    )
    assert client.post("/api/portfolio/goals", json=goal(counts=str(ira))).status_code == 201
    out = client.get("/api/portfolio/goals").json()
    assert [(s["value"], s["stocks"]) for s in out["sources"]] == [
        (4_000, pytest.approx(25)),
        (1_000, 100),
        (3_000, 0),
    ]
    (g,) = out["goals"]
    assert g["have"] == 3_000 and g["saved"] == 0 and g["months"] == 66 and not out["twice"]
    assert g["result"]["curve"][0]["month"] == "2026-12" and g["result"]["curve"][-1]["month"] == "2032-06"
    client.post("/api/portfolio/goals", json=goal(counts="all"))
    assert client.get("/api/portfolio/goals").json()["twice"]


def test_goals_are_kept_changed_backed_up_and_deleted(world, known):  # noqa: F811
    number = client.post("/api/portfolio/goals", json=goal(name="  A   house ")).json()["id"]
    assert goals.saved()[0]["name"] == "A house"
    name = backup.make("manual", "Made by you")
    assert client.put(f"/api/portfolio/goals/{number}", json=goal(monthly=900)).status_code == 204
    assert goals.saved()[0]["monthly"] == 900
    assert client.delete(f"/api/portfolio/goals/{number}").status_code == 204 and goals.saved() == []
    assert client.delete(f"/api/portfolio/goals/{number}").status_code == 404
    assert client.put(f"/api/portfolio/goals/{number}", json=goal()).status_code == 404
    backup.restore(backup.content(name))
    assert goals.saved()[0]["monthly"] == 500


@pytest.mark.parametrize(
    "bad",
    [{"name": " "}, {"amount": 0}, {"monthly": -1}, {"stocks": 101}, {"until": "2026-12"}, {"until": "2067-01"}]
    + [{"until": "2032-13"}, {"counts": "77"}, {"saved": -5}],
)
def test_a_goal_that_cannot_be_right_is_refused(world, known, bad):  # noqa: F811
    assert client.post("/api/portfolio/goals", json=goal(**bad)).status_code == 422 and goals.saved() == []


def test_a_goal_whose_month_has_come_has_no_outcome(world, known, later):  # noqa: F811
    goals.add(goal())
    later("2032-06-03")
    (g,) = goals.view()["goals"]
    assert g["months"] == 0 and g["result"] is None and g["have"] == 10_000 and g["standing"] == "over"


def test_a_missing_price_is_not_counted_as_nothing(world, known):  # noqa: F811
    portfolio.add([trade()])
    goals.add(goal(counts="all"))
    del world["AAA"]
    (g,) = goals.view()["goals"]
    assert g["have"] is None and g["result"] is None


def test_how_a_goal_stands_follows_from_the_past_starts():
    stands = lambda reached, have=1, months=9: goals.standing(have, 100, months, reached)  # noqa: E731
    assert [stands(r) for r in (80, 79.9, 50, 49.9, 0)] == ["ahead", "even", "even", "behind", "behind"]
    assert stands(10, have=100) == "there" and stands(None, months=0) == "over"


def test_what_the_plan_expected_by_now(world, known, later):  # noqa: F811
    known(century())  # nothing grows, so the plan is only what is put in
    ira = accounts.add("House fund", "", False)
    own.add({"kind": "cash", "name": "", "value": 10_000, "day": date(2026, 1, 2), "account": ira})
    goals.add(goal(counts=str(ira), monthly=100))
    (g,) = goals.check()
    assert g["began"] == "2026-12-25" and g["first"] == 10_000 and g["expected"] is None
    later("2027-12-02")
    (g,) = goals.check()
    # Prices rose by about 5% in the year after, so both the goal and what was expected are more dollars now.
    risen = goals._risen("2026-12-25")
    assert 1.04 < risen < 1.06
    assert g["expected"] == pytest.approx(11_200 * risen) and g["amount"] == pytest.approx(60_000 * risen)
    assert g["set"] == 60_000 and g["have"] == 10_000 and g["first"] == 10_000


def test_a_typed_figure_is_compared_with_the_month_it_was_typed_in(world, known, later):  # noqa: F811
    known(century())
    number = goals.add(goal(monthly=100))
    goals.check()
    later("2027-12-25")
    assert goals.check()[0]["expected"] is None  # nothing new was typed in
    amount = goals.check()[0]["amount"]
    # The form sends the amount in today's money, rounded. It is still the same plan.
    assert goals.change(number, goal(monthly=100, saved=11_500, amount=round(amount)))
    (g,) = goals.check()
    assert g["set"] == 60_000 and g["began"] == "2026-12-25" and g["noted"] == "2027-12-25"
    assert g["expected"] == pytest.approx(11_200 * goals._risen("2026-12-25"))


def test_a_new_plan_starts_the_check_afresh_and_a_new_name_does_not(world, known, later):  # noqa: F811
    number = goals.add(goal())
    goals.check()
    later("2028-12-25")
    amount = goals.check()[0]["amount"]
    goals.change(number, goal(name="Flat", amount=amount))
    assert goals.check()[0]["began"] == "2026-12-25"
    goals.change(number, goal(name="Flat", amount=amount, monthly=700, saved=20_000))
    (g,) = goals.check()
    assert (g["began"], g["first"], g["expected"]) == ("2028-12-25", 20_000, None)
    assert g["amount"] == g["set"] == pytest.approx(amount)


def test_without_a_goal_no_source_is_asked(world, monkeypatch):  # noqa: F811
    def never(*_):
        raise AssertionError("asked")

    monkeypatch.setattr(past, "past", never)
    monkeypatch.setattr(accounts, "whole", never)
    assert client.get("/api/portfolio/goals/check").json() == []


def test_the_check_says_the_same_as_the_page(world, known):  # noqa: F811
    goals.add(goal())
    (short,), (long,) = client.get("/api/portfolio/goals/check").json(), goals.view()["goals"]
    assert short["standing"] == long["standing"] and short["result"]["reached"] == long["result"]["reached"]
    assert "curve" not in short["result"]


def test_goals_from_before_the_check_get_a_starting_point(world, known):  # noqa: F811
    with closing(portfolio.connect()) as con, con:
        con.execute("DROP TABLE goals")
        con.execute("CREATE TABLE goals (id INTEGER PRIMARY KEY, name, amount, until, monthly, stocks, counts, saved)")
        con.execute("INSERT INTO goals VALUES (1, 'House', 60000, '2032-06', 500, 60, 'typed', 10000)")
    (g,) = goals.check()
    assert g["began"] == g["noted"] == "2026-12-25" and g["first"] == 10_000 and goals.saved()[0]["first"] == 10_000


def packed(rows) -> bytes:
    text = (
        "This file was created\n\n,Mkt-RF,SMB,HML,RF\n"
        + "\n".join(rows)
        + "\n\n Annual Factors\n  1927,  29.44, 1, 1,   3.12\n"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("F-F_Research_Data_Factors.csv", text)
    return out.getvalue()


def test_the_file_of_returns_is_read_and_checked():
    rows = [f"{m.replace('-', '')},   2.89,  -2.42,  -2.75,   0.22" for m in MONTHS]
    found = past.read(packed(rows))
    assert list(found) == MONTHS and found["1926-07"] == [3.11, 0.22]
    for bad in (rows[:500], rows[:600] + rows[601:]):  # cut short, or with a month missing
        with pytest.raises(market.DataUnavailable):
            past.read(packed(bad))


def test_fees_and_tax_are_taken_as_a_plain_walk_takes_them(known):
    of, rng = past.past(), np.random.default_rng(9)
    for _ in range(30):
        months, part = int(rng.integers(1, 300)), float(rng.integers(0, 101))
        have, monthly, fee, tax = rng.uniform(0, 9e4), rng.uniform(0, 900), rng.uniform(0, 3), rng.uniform(0, 45)
        ends = goals.Plans(part, fee=fee).after_tax(months, have, monthly, tax)
        start = int(rng.integers(0, len(ends)))
        money = have
        for k in range(start, start + months):
            money += monthly
            money *= (1 + part / 100 * of.stocks[k] + (1 - part / 100) * of.cash[k]) * (1 - fee / 100) ** (1 / 12)
        gain = money - have - monthly * months
        kept = money - tax / 100 * max(0, gain)
        assert ends[start] == pytest.approx(kept * of.prices[start] / of.prices[start + months])


@pytest.mark.parametrize(("fee", "tax"), [(0.5, 0), (0, 20), (1, 15)])
def test_the_three_ways_reach_it_after_fees_and_tax_too(known, fee, tax):
    def reached(amount=80_000, months=200, monthly=100.0):
        return goals.outcome(amount, months, monthly, 10_000, 70, fee, tax)["reached"]

    out, free = (goals.outcome(80_000, 200, 100, 10_000, 70, *costs) for costs in ((fee, tax), (0, 0)))
    assert reached(monthly=out["monthly"]) >= goals.SAFE > reached(monthly=out["monthly"] - 1)
    assert reached(amount=out["count_on"]) >= goals.SAFE
    assert reached(months=out["later"]) >= goals.SAFE > reached(months=out["later"] - 1)
    assert out["monthly"] > free["monthly"] and out["middle"] < free["middle"] and out["later"] > free["later"]


def test_a_loss_is_not_taxed(known):
    known(century(-0.01))
    assert goals.outcome(1, 24, 100, 1_000, 100, 0, 30)["middle"] == goals.outcome(1, 24, 100, 1_000, 100)["middle"]


def test_fees_and_tax_are_kept_with_the_goal(world, known):  # noqa: F811
    first = client.post("/api/portfolio/goals", json=goal(fee=0.2, tax=15)).json()
    client.post("/api/portfolio/goals", json=goal(name="Boat"))
    one, two = client.get("/api/portfolio/goals").json()["goals"]
    assert (one["fee"], one["tax"], two["fee"], two["tax"]) == (0.2, 15, 0, 0)
    assert one["result"]["middle"] < two["result"]["middle"] and first
    assert client.put(f"/api/portfolio/goals/{one['id']}", json=goal(fee=0.2, tax=0)).status_code == 204
    for bad in ({"fee": 6}, {"fee": -1}, {"tax": 61}, {"tax": -1}):
        assert client.post("/api/portfolio/goals", json=goal(**bad)).status_code == 422
