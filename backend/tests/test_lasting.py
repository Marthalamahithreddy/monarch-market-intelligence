import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_goals import MONTHS, century, known  # noqa: F401
from test_portfolio import trade, world  # noqa: F401

from app import accounts, goals, lasting, own, past, portfolio
from app.main import app

client = TestClient(app)


def ask(**new):
    given = {"spend": 1_000, "years": 20, "stocks": 60, "counts": "typed", "saved": 300_000} | new
    return client.get("/api/portfolio/lasting", params=given)


def walk(of: past.Past, start: int, months: int, part: float, have: float, spend: float) -> tuple[int, float]:
    """One month after another: take out what $1 of the first day buys, then live through the market."""
    money, paid = have, 0
    for k in range(start, start + months):
        cost = spend * of.prices[k] / of.prices[start]
        if money < cost * (1 - 1e-9):
            return paid, 0.0
        money, paid = money - cost, paid + 1
        money *= 1 + part / 100 * of.stocks[k] + (1 - part / 100) * of.cash[k]
    return paid, money * of.prices[start] / of.prices[start + months]


def test_money_that_does_not_grow_is_simply_divided(known):  # noqa: F811
    known(century())
    out = lasting.outcome(12_000, 100, 10, 100)
    assert out["lasted"] == out["starts"] == len(MONTHS) - 119 and out["middle"] == 0 and out["poor_months"] is None
    assert out["spend"] == out["always"] == 100 and out["have"] == 12_000 and out["rate"] == pytest.approx(10)
    out = lasting.outcome(11_999, 100, 10, 100)
    assert out["lasted"] == 0 and out["worst"]["months"] == out["poor_months"] == 119
    assert out["spend"] == 99 and out["curve"][0]["poor"] == 11_999


def test_what_is_taken_out_rises_with_prices(known):  # noqa: F811
    known(century(rise=0.01))
    # $100, then $101, then $102.01: money that earns nothing is gone sooner.
    assert lasting.outcome(100 + 101 + 102.01 + 50, 100, 1, 0)["worst"]["months"] == 3
    known(century(cash=0.01, rise=0.01))  # unless it earns as much as prices rise
    assert lasting.outcome(1_200, 100, 1, 0)["lasted"] == len(MONTHS) - 11


def test_every_start_is_lived_through_month_by_month(known):  # noqa: F811
    """The quick way gives what a plain walk through each stretch of the past gives."""
    of, rng = past.past(), np.random.default_rng(5)
    ran_out = 0
    for _ in range(40):
        months, part = int(rng.integers(1, 400)), float(rng.integers(0, 101))
        have, spend = rng.uniform(1e4, 9e5), rng.uniform(100, 9_000)
        living = lasting.Living(part)
        lasted, left = living.lasted(have, spend, months), living.left(have, spend, months, months)
        start = int(rng.integers(0, len(lasted)))
        paid, money = walk(of, start, months, part, have, spend)
        assert lasted[start] == paid and left[start] == pytest.approx(money, abs=1)
        ran_out += paid < months
    assert 5 < ran_out < 35


@pytest.mark.parametrize(
    ("have", "spend", "years", "stocks"), [(300_000, 2_000, 20, 60), (1e6, 5_500, 30, 100), (50_000, 900, 5, 0)]
)
def test_the_amounts_it_names_really_last(known, have, spend, years, stocks):  # noqa: F811
    def part(have, spend):
        out = lasting.outcome(have, spend, years, stocks)
        return out["lasted"] / out["starts"]

    out = lasting.outcome(have, spend, years, stocks)
    assert part(have, out["spend"]) >= 0.9 > part(have, out["spend"] + 1)
    assert part(out["have"], spend) >= 0.9 > part(out["have"] - spend / 50, spend)
    assert part(have, out["always"]) == 1 > part(have, out["always"] + 1)
    assert out["always"] <= out["spend"]


def test_the_lines_start_at_what_there_is_and_never_go_below_nothing(known):  # noqa: F811
    out = lasting.outcome(300_000, 2_500, 30, 80)
    first, last = out["curve"][0], out["curve"][-1]
    assert first["poor"] == first["good"] == pytest.approx(300_000) and last["month"] == 360
    assert all(0 <= p["poor"] <= p["middle"] <= p["good"] for p in out["curve"]) and len(out["curve"]) <= 62
    assert out["poor"] == 0 and out["poor_months"] < 360
    soonest = lasting.Living(80).lasted(300_000, 2_500, 360).min()
    assert out["worst"]["months"] == soonest <= out["poor_months"]


def test_it_can_count_what_the_user_owns_without_a_home(world, known):  # noqa: F811
    ira = accounts.add("IRA", "", True)
    portfolio.add([trade(shares=10)])
    day = goals.datetime(2026, 1, 2).date()
    own.add({"kind": "cash", "name": "", "value": 3_000, "day": day, "account": ira})
    own.add({"kind": "property", "name": "Home", "value": 9e5, "day": day, "account": ira})
    assert ask(counts="all").json()["now"] == 4_000 and ask(counts=str(ira)).json()["now"] == 3_000
    del world["AAA"]
    missing = ask(counts="all")
    assert missing.status_code == 404 and "price is missing" in missing.json()["detail"]


@pytest.mark.parametrize(
    "bad",
    [{"spend": 0}, {"spend": -5}, {"spend": "nan"}, {"years": 0}, {"years": 41}, {"stocks": 101}, {"stocks": -1}]
    + [{"saved": 0}, {"saved": 1e12}, {"counts": "all"}, {"spend": 1e300}],
)
def test_what_cannot_be_right_is_refused(world, known, bad):  # noqa: F811
    assert ask(**bad).status_code == 422


def test_an_account_that_is_gone(world, known):  # noqa: F811
    assert ask(counts="77").status_code >= 400


def test_fees_and_tax_make_it_last_less_long(known):  # noqa: F811
    def out(have=300_000, spend=1_500, fee=0.8, tax=20):
        return lasting.outcome(have, spend, 20, 60, fee, tax)

    costly, free = out(), out(fee=0, tax=0)
    assert costly["taken"] == pytest.approx(1_875) and costly["rate"] == pytest.approx(7.5) and free["taken"] == 1_500
    assert costly["lasted"] < free["lasted"] and costly["spend"] < free["spend"] and costly["have"] > free["have"]
    part = [o["lasted"] / o["starts"] for o in (out(spend=costly["spend"]), out(spend=costly["spend"] + 1))]
    assert part[0] >= 0.9 > part[1]
    assert out(spend=costly["always"])["lasted"] == costly["starts"] > out(spend=costly["always"] + 1)["lasted"]
    # Only a tax: the same as taking out that much more.
    assert out(fee=0)["curve"] == lasting.outcome(300_000, 1_875, 20, 60)["curve"]


def test_fees_and_tax_are_asked_for_and_checked(world, known):  # noqa: F811
    assert ask().json()["tax"] == 0 and ask(fee=0.5, tax=10).json()["taken"] == pytest.approx(1_000 / 0.9)
    assert [ask(**bad).status_code for bad in ({"fee": 9}, {"tax": 80}, {"tax": -1})] == [422, 422, 422]
