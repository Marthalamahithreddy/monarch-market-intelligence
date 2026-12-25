import random

import pytest
from fastapi.testclient import TestClient
from test_portfolio import trade, world  # noqa: F401

from app import backup, mix, portfolio
from app.main import app

client = TestClient(app)


def test_new_money_goes_where_it_is_short():
    now = {"fund": 6_000, "stock": 4_000}
    assert mix.divide(now, {"fund": 70, "stock": 30}, 1_000) == pytest.approx({"fund": 1_000, "stock": 0})
    assert mix.divide(now, {"fund": 60, "stock": 40}, 1_000) == pytest.approx({"fund": 600, "stock": 400})
    assert mix.divide({}, {"fund": 80, "cash": 20}, 500) == pytest.approx({"fund": 400, "cash": 100})


def test_every_dollar_is_placed_and_nothing_is_sold():
    rng = random.Random(4)
    for _ in range(500):
        kinds = rng.sample(mix.KINDS, rng.randint(1, 6))
        now = {k: rng.choice([0, rng.uniform(0, 1e5)]) for k in mix.KINDS}
        parts = [rng.uniform(1, 9) for _ in kinds]
        wanted = {k: 100 * p / sum(parts) for k, p in zip(kinds, parts, strict=True)}
        amount = rng.uniform(1, 1e5)
        new = mix.divide(now, wanted, amount)
        assert min(new.values()) >= 0 and sum(new.values()) == pytest.approx(amount)

        def off(values, wanted=wanted):
            whole = sum(values.values())
            return sum(abs(100 * values.get(k, 0) / whole - wanted.get(k, 0)) for k in mix.KINDS)

        spread = {k: now[k] + amount * wanted.get(k, 0) / 100 for k in mix.KINDS}
        assert off({k: now[k] + new.get(k, 0) for k in mix.KINDS}) <= off(spread) + 1e-6


def test_the_amount_that_reaches_the_mix():
    now, wanted = {"fund": 6_000, "stock": 4_000}, {"fund": 70, "stock": 30}
    need = mix.exact(now, wanted)
    new = mix.divide(now, wanted, need)
    assert (now["fund"] + new["fund"]) / (10_000 + need) == pytest.approx(0.7) and new["stock"] == pytest.approx(0)
    assert mix.exact({"gold": 5, "fund": 5}, {"fund": 100}) is None  # only a sale could do it
    assert mix.exact({"fund": 5}, {"fund": 100}) == 0


def test_the_choice_is_kept_and_backed_up(world):  # noqa: F811
    portfolio.add([trade()])
    before = client.get("/api/portfolio/new-money?amount=1000").json()
    assert not before["chosen"] and before["exact"] is None
    assert client.put("/api/portfolio/mix", json={"mix": {"fund": 50, "stock": 50, "gold": 0}}).status_code == 204
    out = client.get("/api/portfolio/new-money?amount=1000").json()
    assert out["chosen"] and sum(r["add"] for r in out["rows"]) == pytest.approx(1000)
    name = backup.make("manual", "Made by you")
    client.put("/api/portfolio/mix", json={"mix": {"cash": 100}})
    backup.restore(backup.content(name))
    assert mix.saved() == {"fund": 50, "stock": 50}


@pytest.mark.parametrize(
    "bad", [{"fund": 60}, {"fund": 60, "stock": 50}, {"house": 100}, {}, {"fund": 101}, {"fund": -5, "stock": 105}]
)
def test_a_mix_that_cannot_be_right_is_refused(world, bad):  # noqa: F811
    assert client.put("/api/portfolio/mix", json={"mix": bad}).status_code == 422
    assert mix.saved() == {}


def test_what_cannot_be_topped_up_is_left_out(world):  # noqa: F811
    mix.save({"fund": 100})
    split = [{"group": "property", "value": 9_000, "weight": 90}, {"group": "fund", "value": 1_000, "weight": 10}]
    out = mix.plan(split, 0)
    assert out["left_out"] == 9_000 and out["rows"][0]["now"] == 100
