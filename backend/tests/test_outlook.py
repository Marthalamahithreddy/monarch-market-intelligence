import pytest

from app import outlook

FACTS = {
    "price": 100.0, "property": False, "now": 20.0, "usual": 20.0, "alike": 20.0, "alike_name": "Software",
    "ahead": 6.0, "moved": 0.0, "apart": 1.2, "past": 6.0, "past_years": 5, "sales": 5.0, "pays": 1.0, "cover": 40.0,
    "loss": False, "losses": False, "short": False, "debt": 1.0, "results": None, "times": 1.0, "drop": -20.0,
    "trend": 5.0, "safe": 4.0,
}  # fmt: skip


@pytest.fixture
def known(monkeypatch):
    def use(**changes):
        monkeypatch.setattr(outlook, "_known", lambda s: FACTS | changes)

    return use


def test_the_sums():
    assert outlook.yearly(7, 20, 20, 2) == pytest.approx(9)
    # Half the price for the same profit costs 13% a year over five years.
    assert outlook.yearly(0, 20, 10, 0) == pytest.approx(-12.94, abs=0.01)
    found = outlook.cases(7, 20, 20, 2)
    assert found["low"] < found["middle"] < found["high"]


@pytest.mark.parametrize(
    ("middle", "side"), [(10, "bullish"), (9.9, "neutral"), (4, "neutral"), (3.9, "bearish"), (-8, "bearish")]
)
def test_bullish_beats_the_market_and_bearish_loses_to_a_bond(middle, side):
    assert outlook.lean({"middle": middle}, 4.0) == side


def test_growth_is_pulled_towards_the_ordinary():
    assert outlook.our_growth(200, 40) == 12  # 15, 15 and 6
    assert outlook.our_growth(-60, -60) == -1  # -5, -5 and 6
    assert outlook.our_growth(None, 8) == 7
    assert outlook.our_growth(None, None) is None


def test_the_price_of_profit_goes_only_halfway_back():
    assert outlook.our_multiple(20, 20, 20) == 20
    assert outlook.our_multiple(9, 36, 36) == 18  # not above 35
    assert outlook.our_multiple(230, 60, 12) == 74
    assert outlook.our_multiple(20, None, None) is None


def test_one_odd_year_does_not_stand_for_the_business():
    charge = {"last": 8.0, "this": 2.0, "next": 9.0}
    gain = {"last": 6.0, "this": 11.0, "next": 7.0}
    steady = {"last": 6.0, "this": 6.5, "next": 7.0}
    soaring = {"last": 3.0, "this": 9.0, "next": 16.0}
    assert outlook.ordinary_profit(charge) == (8.5, False)
    assert outlook.ordinary_profit(gain) == (6.5, False)
    assert outlook.ordinary_profit(steady) == (6.5, True)
    assert outlook.ordinary_profit(soaring) == (9.0, True)


def test_past_multiples_are_lowered_where_forecasts_leave_out_charges():
    ahead = {"last": 4.0, "this": 5.0, "next": 5.5, "currency": "USD", "adjusted": True}
    assert outlook.profit_multiple(100, 25, ahead) == (20, 0.8)
    assert outlook.profit_multiple(100, 25, ahead | {"adjusted": False}) == (20, 1)
    # A forecast in another currency says nothing about a price in dollars.
    assert outlook.profit_multiple(100, 25, ahead | {"currency": "TWD"}) == (25, 1)
    assert outlook.profit_multiple(100, None, None) == (None, 1)


def test_sales_growth_ignores_a_single_bad_first_year():
    annual = [{"revenue": v} for v in (47, 17, 30, 50, 55, 58, 60)]
    rate, years = outlook.sales_growth(annual)
    assert years == 5 and rate == pytest.approx(10)
    assert outlook.sales_growth([{"revenue": v} for v in (100, 104, 109, 113, 118, 122)])[0] == pytest.approx(
        4, abs=0.6
    )
    assert outlook.sales_growth([{"revenue": 5}]) == (None, 0)


def test_confidence_is_never_high_and_any_doubt_makes_it_low(known):
    known(now=14.0, ahead=14.0, past=14.0)
    out = outlook.outlook("X")["guess"]
    assert (out["lean"], out["confidence"], out["doubts"]) == ("bullish", "medium", [])
    known(now=14.0, ahead=14.0, past=14.0, losses=True)
    assert outlook.outlook("X")["guess"]["confidence"] == "low"
    known()
    ordinary = outlook.outlook("X")["guess"]
    assert (ordinary["lean"], ordinary["confidence"]) == ("neutral", "low")


def test_a_return_too_good_to_be_true_is_doubted(known):
    known(now=8.0, usual=35.0, alike=35.0, ahead=15.0, past=15.0)
    out = outlook.outlook("X")["guess"]
    assert out["yearly"]["middle"] > 20 and out["confidence"] == "low"
    assert "investors see a problem" in out["doubts"][0]


def test_the_readers_own_numbers_replace_ours(known):
    known()
    ours = outlook.outlook("X")["guess"]
    out = outlook.outlook("X", growth=15.0, later=30.0)["guess"]
    assert ours["lean"] == "neutral" and not ours["own"]
    assert out["lean"] == "bullish" and out["own"]
    assert out["used"] == {"growth": 15, "later": 30} and out["ours"] == ours["used"]
    assert out["price"]["low"] < out["price"]["middle"] < out["price"]["high"]
    assert out["price"]["middle"] == pytest.approx(100 * 1.15**5 * 1.5)


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"now": None, "loss": True}, "loss"),
        ({"now": None}, "figures"),
        ({"property": True}, "property"),
        ({"usual": None, "alike": None}, "figures"),
    ],
)
def test_says_why_there_is_no_estimate(known, changes, why):
    known(**changes)
    out = outlook.outlook("X")
    assert out["guess"] is None and out["why_not"] == why


def test_a_fund_has_no_outlook(monkeypatch):
    monkeypatch.setattr(outlook, "_known", lambda s: None)
    assert outlook.outlook("VOO")["why_not"] == "fund"


def test_reasons_name_both_sides_and_leave_out_the_ordinary():
    assert outlook.reasons(FACTS) == []
    found = outlook.reasons(FACTS | {"ahead": 12.0, "moved": -4.0, "sales": -3.0, "now": 30.0, "pays": 3.0})
    assert [r["up"] for r in found] == [True, False, False, False, True]
    assert found[1]["text"] == "Analysts have cut their profit forecast for next year by 4% in three months."


def test_a_rising_or_falling_price_is_never_a_reason():
    assert outlook.reasons(FACTS | {"trend": 60.0}) == outlook.reasons(FACTS | {"trend": -60.0})


def test_the_most_serious_risks_come_first_and_few_are_shown():
    everything = {"loss": True, "cover": 150.0, "debt": 7.0, "now": 40.0, "results": "January 28", "drop": -60.0}
    found = outlook.risks(FACTS | everything)
    assert len(found) == outlook.MOST_RISKS and found[0].startswith("It made a loss")
    assert outlook.risks(FACTS) == []
