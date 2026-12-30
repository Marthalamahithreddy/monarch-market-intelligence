import pytest

from app import costs, funds, market


def held(symbol, value, group="fund"):
    return {"symbol": symbol, "name": symbol, "value": value, "group": group}


def row(name, weight, cusip=None):
    return {"name": name, "cusip": cusip, "symbol": None, "weight": weight}


@pytest.fixture
def lists(monkeypatch):
    fees = {"LOW": 0.03, "HIGH": 1.0, "NEW": None}
    inside = {
        "LOW": {"full": True, "rows": [row("Apple Inc", 60, "037833100"), row("Coca-Cola Co", 40, "191216100")]},
        "HIGH": {"full": True, "rows": [row("APPLE INC.", 50), row("Nvidia Corp", 50, "67066G104")]},
        "NEW": {"full": False, "rows": [row("Apple Inc", 100, "037833100")]},
    }
    monkeypatch.setattr(market, "sort_of", lambda s: {"fee": fees[s]})
    monkeypatch.setattr(funds, "inside", lambda s: inside[s])
    return inside


def test_the_fee_grows_with_the_money():
    assert costs.given_up(10_000, 0, 20) == 0
    assert costs.given_up(10_000, 1.0, 1, growth=0) == pytest.approx(100)
    # Worked out one year at a time.
    free = paid = 10_000.0
    for _ in range(20):
        free, paid = free * 1.06, paid * 1.06 * 0.99
    assert costs.given_up(10_000, 1.0, 20) == pytest.approx(free - paid)


def test_what_the_funds_cost_together(lists):
    out = costs.of_portfolio([held("LOW", 9_000), held("HIGH", 1_000), held("NEW", 500), held("AAPL", 5_000, "stock")])
    assert [(f["symbol"], round(f["yearly"], 2)) for f in out["funds"]] == [("HIGH", 10.0), ("LOW", 2.7)]
    assert out["yearly"] == pytest.approx(12.7) and out["fee"] == pytest.approx(0.127)
    assert out["unknown"] == ["NEW"]
    assert out["later"][1]["amount"] == pytest.approx(costs.given_up(9_000, 0.03, 20) + costs.given_up(1_000, 1.0, 20))


def test_funds_with_mostly_the_same_companies(lists):
    # The same company under a code in one list and only a name in the other.
    assert costs.in_common(lists["LOW"]["rows"], lists["HIGH"]["rows"]) == 50
    out = costs.of_portfolio([held("LOW", 1), held("HIGH", 1), held("NEW", 1)])
    assert out["alike"] == [{"funds": ["LOW", "HIGH"], "same": 50}]  # a short list is not compared
    lists["HIGH"]["rows"][0]["weight"] = 49
    assert costs.of_portfolio([held("LOW", 1), held("HIGH", 1)])["alike"] == []


def test_without_a_fund_there_is_nothing_to_say(lists):
    assert costs.of_portfolio([held("AAPL", 5_000, "stock")]) is None and costs.of_portfolio([]) is None


def test_a_fee_that_cannot_be_looked_up_is_not_zero(lists, monkeypatch):
    monkeypatch.setattr(market, "sort_of", lambda s: 1 / 0)
    out = costs.of_portfolio([held("LOW", 9_000)])
    assert (out["funds"], out["unknown"], out["fee"]) == ([], ["LOW"], None)
