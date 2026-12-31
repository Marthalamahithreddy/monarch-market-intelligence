"""A monthly amount that rises, and single sums in or out: for goals, and for money that has to last."""

import json
from contextlib import closing

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_goals import century, goal, known, later  # noqa: F401
from test_portfolio import world  # noqa: F401

from app import goals, lasting, past, portfolio
from app.main import app

client = TestClient(app)


def one(month: str, amount: float, name: str = "") -> dict:
    return {"month": month, "amount": amount, "name": name}


def some_sums(rng, months: int, most: float) -> dict[int, float]:
    at = rng.choice(np.arange(1, months + 1), size=min(months, int(rng.integers(1, 5))), replace=False)
    return {int(m): float(rng.uniform(-most, most)) for m in sorted(at)}


def walk(of, start, months, part, have, monthly, *, fee=0.0, tax=0.0, rise=0.0, into=0, sums=None):
    """One month after another, in the dollars of the time. The end in the money of the start, and if a sum failed."""
    money = put_in = have
    failed = False
    for k in range(months + 1):
        amount = (sums or {}).get(k, 0.0) * of.prices[start + k] / of.prices[start]
        if money + amount < 0:
            failed, amount = True, -money
        money, put_in = money + amount, put_in + amount
        if k == months:
            break
        paid = monthly
        for _ in range((into + k) // 12):
            paid *= 1 + rise / 100
        money, put_in = money + paid, put_in + paid
        made = part / 100 * of.stocks[start + k] + (1 - part / 100) * of.cash[start + k]
        money *= (1 + made) * (1 - fee / 100) ** (1 / 12)
    money -= tax / 100 * max(0.0, money - put_in)
    return max(0.0, money) * of.prices[start] / of.prices[start + months], failed


def test_five_hundred_dollars_rising_by_three_percent(known):  # noqa: F811
    known(century())
    assert goals.outcome(1, 240, 500, 0, 60)["put_in"] == 120_000
    out = goals.outcome(1, 240, 500, 0, 60, rise=3)
    assert out["put_in"] == pytest.approx(sum(500 * 12 * 1.03**y for y in range(20))) == pytest.approx(161_222, abs=1)
    assert out["middle"] == pytest.approx(out["put_in"])
    # Ten months into its year, it rises after two more.
    assert goals.outcome(1, 4, 100, 0, 60, rise=10, into=10)["put_in"] == pytest.approx(420)


def test_every_start_is_lived_through_month_by_month(known):  # noqa: F811
    of, rng = past.past(), np.random.default_rng(12)
    broken = 0
    for _ in range(150):
        months, part = int(rng.integers(1, 260)), float(rng.integers(0, 101))
        have, monthly = rng.uniform(0, 6e4), rng.uniform(0, 900)
        fee, tax = rng.uniform(0, 3), rng.uniform(0, 45)
        way = {"rise": rng.uniform(0, 12), "into": int(rng.integers(0, 12)), "sums": some_sums(rng, months, 6e4)}
        ends, short = goals.Plans(part, fee=fee).after_tax(months, have, monthly, tax, **way)
        start = int(rng.integers(0, len(ends)))
        money, failed = walk(of, start, months, part, have, monthly, fee=fee, tax=tax, **way)
        assert ends[start] == pytest.approx(money, abs=0.01) and short[start] == failed
        broken += failed
    assert 20 < broken < 130


@pytest.mark.parametrize("sums", [{30: 9_000.0}, {60: -12_000.0}, {12: -9_000.0, 80: 15_000.0, 200: -20_000.0}])
@pytest.mark.parametrize("tax", [0, 20])
def test_the_three_ways_reach_it(known, sums, tax):  # noqa: F811
    way = {"rise": 3, "into": 5, "sums": sums}

    def reached(amount=90_000, months=200, monthly=100.0):
        return goals.outcome(amount, months, monthly, 10_000, 70, 0.3, tax, **way)["reached"]

    out = goals.outcome(90_000, 200, 100, 10_000, 70, 0.3, tax, **way)
    assert reached(monthly=out["monthly"]) >= goals.SAFE > reached(monthly=out["monthly"] - 1)
    assert out["count_on"] == 0 or reached(amount=out["count_on"]) >= goals.SAFE > reached(out["count_on"] * 1.001)
    if out["later"]:
        assert reached(months=out["later"]) >= goals.SAFE > reached(months=out["later"] - 1)


def test_a_sum_there_is_not_enough_for_is_not_getting_there(known):  # noqa: F811
    known(century())
    # $1,000 and $100 a month: $1,600 by the sixth month. The rest comes too late to pay for it.
    out = goals.outcome(500, 24, 100, 1_000, 60, sums={6: -2_000.0})
    assert out["reached"] == out["count_on"] == 0 and out["short"] == 100 and out["later"] is None
    assert out["monthly"] == 167  # six payments and the $1,000 make $2,000
    out = goals.outcome(500, 24, 100, 1_000, 60, sums={6: -1_600.0})
    assert out["reached"] == 100 and out["short"] == 0 and out["middle"] == pytest.approx(1_800)
    assert {5, 6} <= {p["month"] for p in out["curve"]}


def test_a_sum_is_in_todays_money(known):  # noqa: F811
    known(century(cash=0.01, rise=0.01))  # money that keeps up with prices
    out = goals.outcome(1, 24, 0, 5_000, 0, sums={12: -2_000.0, 24: 700.0})
    assert out["middle"] == pytest.approx(3_700) and out["put_in"] == 5_700


def test_a_goal_keeps_them_and_moves_on(world, known, later):  # noqa: F811
    known(century())
    sums = [one("2029-06", 9_000, " An  inheritance "), one("2027-03", -4_000, "Car")]
    made = client.post("/api/portfolio/goals", json=goal(rise=10, sums=sums))
    assert made.status_code == 201, made.text

    def look():
        return goals.check()[0]

    g = look()
    assert [x["name"] for x in g["sums"]] == ["Car", "An inheritance"] and g["monthly"] == 500
    assert g["result"]["put_in"] == pytest.approx(10_000 + 9_000 + sum(500 * 1.1 ** (k // 12) for k in range(66)))

    later("2028-12-10")  # two years on, and prices are 10% higher
    g = look()
    assert g["monthly"] == pytest.approx(605) and g["rise"] == 10
    risen = g["amount"] / 60_000
    assert risen == pytest.approx(1.1, abs=0.005) and g["missed"]
    assert g["sums"] == [one("2029-06", pytest.approx(9_000 * risen), "An inheritance")]

    # The same plan with a newer figure, as the form sends it: the starting point stays.
    same = goal(amount=round(g["amount"]), monthly=round(g["monthly"], 2), rise=10, saved=19_000)
    same["sums"] = [one("2029-06", round(9_000 * risen), "From an aunt")]
    assert client.put("/api/portfolio/goals/1", json=same).status_code == 204
    (kept,) = goals.saved()
    assert kept["began"] == "2026-12-25" and kept["monthly"] == 500 and kept["amount"] == 60_000
    assert kept["sums"] == [one("2027-03", -4_000, "Car"), one("2029-06", 9_000, "From an aunt")]
    # 10,000, less the car, and two years of payments. In today's money: 10% more dollars.
    assert look()["expected"] == pytest.approx((10_000 - 4_000 + 6_000 + 6_600) * risen) and not look()["missed"]

    for new in ({"rise": 9}, {"monthly": 700}, {"sums": []}, {"sums": [one("2029-07", 9_900)]}):
        with closing(portfolio.connect()) as con, con:
            before = con.execute("SELECT * FROM goals").fetchone()
        assert client.put("/api/portfolio/goals/1", json=same | new).status_code == 204
        (g,) = goals.saved()
        assert g["began"] is None and "2027-03" not in {x["month"] for x in g["sums"]}
        with closing(portfolio.connect()) as con, con:
            con.execute("DELETE FROM goals")
            con.execute(f"INSERT INTO goals VALUES ({','.join('?' * len(before))})", tuple(before))


def test_it_is_not_there_while_a_sum_still_goes_out(world, known):  # noqa: F811
    known(century())
    client.post("/api/portfolio/goals", json=goal(saved=70_000, monthly=0, sums=[one("2028-01", -20_000)]))
    client.post("/api/portfolio/goals", json=goal(saved=70_000, monthly=0, sums=[one("2028-01", 5)]))
    assert [g["standing"] for g in goals.check()] == ["behind", "there"]


@pytest.mark.parametrize(
    "bad",
    [
        {"rise": -1},
        {"rise": 21},
        {"rise": "nan"},
        {"sums": [one("2026-12", 5)]},
        {"sums": [one("2032-07", 5)]},
        {"sums": [one("2027-13", 5)]},
        {"sums": [one("2028-01", 0)]},
        {"sums": [one("2028-01", 1e10)]},
        {"sums": [one("2028-01", 5, "x" * 41)]},
        {"sums": [one("2028-01", 5)] * 11},
    ],
)
def test_what_cannot_be_right_is_refused(world, known, bad):  # noqa: F811
    assert client.post("/api/portfolio/goals", json=goal(**bad)).status_code == 422 and not goals.saved()


def test_a_goal_from_before_has_neither(world, known):  # noqa: F811
    with closing(portfolio.connect()) as con, con:
        con.execute("DROP TABLE goals")
        con.execute("CREATE TABLE goals (id INTEGER PRIMARY KEY, name, amount, until, monthly, stocks, counts, saved)")
        con.execute("INSERT INTO goals VALUES (1, 'House', 60000, '2032-06', 500, 60, 'typed', 10000)")
    (g,) = goals.check()
    assert g["rise"] == 0 and g["sums"] == [] and g["result"]["put_in"] == 10_000 + 66 * 500
    plain = goals.outcome(60_000, 66, 500, 10_000, 60)
    same = ("reached", "put_in", "poor", "middle", "good", "monthly", "count_on")
    assert all(g["result"][k] == plain[k] for k in same) and plain["short"] == 0


# --- Money that has to last --------------------------------------------------------------------------


def live(of, start, months, part, have, spend, sums) -> tuple[int, float]:
    """One month after another: a single sum first, then what $1 of the first day buys, then the market."""
    money = have
    for k in range(months):
        dearer = of.prices[start + k] / of.prices[start]
        money += sums.get(k, 0.0) * dearer
        if money < spend * dearer * (1 - 1e-9) or money < 0:
            return k, 0.0
        money -= spend * dearer
        money *= 1 + part / 100 * of.stocks[start + k] + (1 - part / 100) * of.cash[start + k]
    return months, money * of.prices[start] / of.prices[start + months]


def test_living_from_it_with_single_sums_month_by_month(known):  # noqa: F811
    of, rng = past.past(), np.random.default_rng(8)
    ran_out = 0
    for _ in range(200):
        months, part = int(rng.integers(2, 400)), float(rng.integers(0, 101))
        have, spend = rng.uniform(1e4, 9e5), rng.uniform(100, 7_000)
        sums = some_sums(rng, months - 1, 2e5)
        living = lasting.Living(part, sums=sums)
        lasted, left = living.lasted(have, spend, months), living.left(have, spend, months, months)
        start = int(rng.integers(0, len(lasted)))
        paid, money = live(of, start, months, part, have, spend, sums)
        assert lasted[start] == paid and left[start] == pytest.approx(money, abs=1)
        # What it needs is exactly enough, and so is the most that can be taken out.
        need, most = living.need(months, spend)[start], living.most(have, months)[start]
        assert live(of, start, months, part, need + 1, spend, sums)[0] == months
        assert live(of, start, months, part, need - 1, spend, sums)[0] < months
        assert most == 0 or live(of, start, months, part, have, most * 0.9999, sums)[0] == months
        assert live(of, start, months, part, have, most * 1.0001 + 0.01, sums)[0] < months
        ran_out += paid < months
    assert 40 < ran_out < 160


def test_a_car_and_an_inheritance(known):  # noqa: F811
    known(century())
    out = lasting.outcome(12_000, 100, 10, 100, sums={60: -2_000.0})
    assert out["worst"]["months"] == 100 and out["have"] == 14_000 and out["spend"] == 83
    out = lasting.outcome(12_000, 100, 10, 100, sums={60: 3_000.0})
    assert out["lasted"] == out["starts"] and out["middle"] == pytest.approx(3_000) and out["spend"] == 125
    # One that comes after the money is gone does not bring it back.
    out = lasting.outcome(3_000, 100, 10, 100, sums={60: 50_000.0})
    assert out["worst"]["months"] == 30 and out["good"] == 0 and out["have"] == 6_000 and out["spend"] == 50
    # A tax on what is taken out counts for the car as well, but not for what comes in.
    out = lasting.outcome(12_000, 80, 10, 100, tax=20, sums={60: -1_600.0})
    assert out["have"] == 14_000 and out["worst"]["months"] == 100
    # A sum that is more than there is leaves nothing to live from.
    assert lasting.outcome(1_000, 10, 1, 100, sums={6: -5_000.0})["spend"] == 0


def test_the_amounts_it_names_really_last(known):  # noqa: F811
    sums = {40: -30_000.0, 150: 60_000.0}

    def part(have=300_000, spend=1_800):
        out = lasting.outcome(have, spend, 20, 60, 0.4, 10, sums=sums)
        return out["lasted"] / out["starts"]

    out = lasting.outcome(300_000, 1_800, 20, 60, 0.4, 10, sums=sums)
    assert part(spend=out["spend"]) >= 0.9 > part(spend=out["spend"] + 1)
    assert part(have=out["have"]) >= 0.9 > part(have=out["have"] - 50)
    assert part(spend=out["always"]) == 1 > part(spend=out["always"] + 1)


def test_the_page_asks_for_them(world, known, later):  # noqa: F811
    def ask(sums, **new):
        given = {"spend": 1_000, "years": 20, "stocks": 60, "counts": "typed", "saved": 300_000} | new
        text = sums if isinstance(sums, str) else json.dumps(sums)
        return client.get("/api/portfolio/lasting", params=given | {"sums": text})

    plain, both = ask([]).json(), ask([one("2030-01", -50_000, "Car"), one("2028-01", 9_000)]).json()
    assert plain["sums"] == [] and [x["month"] for x in both["sums"]] == ["2028-01", "2030-01"]
    assert both["lasted"] < plain["lasted"] and both["have"] > plain["have"]
    # A month that has come is in what there is by now. One after the last payment is refused.
    assert ask([one("2026-12", -50_000)]).json() == plain
    assert ask([one("2046-11", -5)]).status_code == 200 and ask([one("2046-12", -5)]).status_code == 422
    for bad in ("x", "{}", '[{"month": "2030-01"}]', [one("2030-01", 0)], [one("2030-01", 5)] * 11):
        assert ask(bad).status_code == 422
