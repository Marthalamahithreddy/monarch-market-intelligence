"""Companies that left the market, and tickers that belong to another company now."""

from datetime import date, datetime

import pandas as pd
import pytest
from test_portfolio import trade, world  # noqa: F401
from test_practice import at
from test_practice import world as desk  # noqa: F401

from app import accounts, afterwards, departed, feeds, market, portfolio, practice, watchlist


@pytest.fixture
def left(world, monkeypatch):  # noqa: F811
    """GONE has disappeared from Yahoo and from the exchanges. AAA has prices from 2024 on."""
    daily, quote = market.daily, watchlist.latest_quote

    def nothing(symbol, *_):
        raise market.DataUnavailable(f"No price history found for {symbol}.")

    monkeypatch.setattr(market, "daily", lambda s, *a: nothing(s) if s == "GONE" else daily(s, *a))
    monkeypatch.setattr(watchlist, "latest_quote", lambda s: nothing(s) if s == "GONE" else quote(s))
    monkeypatch.setattr(departed, "gone", lambda s: s == "GONE")
    return world


def test_a_company_sold_before_it_left_counts_with_its_own_trades(left):
    portfolio.add([trade(), trade("GONE", price=50.0), trade("GONE", "2025-03-03", "sell", price=70.0)])
    out = portfolio.view()
    assert [h["symbol"] for h in out["holdings"]] == ["AAA"] and out["notes"] == []
    assert [(s["symbol"], s["gain"], s["left"]) for s in out["sold"]] == [("GONE", 200.0, "gone")]
    alone = out["holdings"][0]
    assert out["total"]["gain"] == pytest.approx(alone["gain"] + 200)
    then = {p["date"]: p["value"] for p in out["curve"]}
    assert then["2025-02-03"] == pytest.approx(10 * 50 + 10 * 100)
    assert out["today"] is None or out["today"]["late"] == []


def test_shares_that_were_never_sold_count_at_the_last_price_and_say_so(left):
    portfolio.add([trade(), trade("GONE", price=50.0)])
    out = portfolio.view()
    row = next(h for h in out["holdings"] if h["symbol"] == "GONE")
    assert (row["value"], row["gain"], row["left"], row["old"], row["sector"]) == (500, 0, "gone", True, "Unknown")
    assert out["total"]["value"] == pytest.approx(500 + out["holdings"][0]["value"])
    assert "Nothing trades as GONE now." in out["notes"][0] and "$50.00" in out["notes"][0]


def test_more_shares_than_there_were_can_still_not_be_sold(left):
    portfolio.add([trade("GONE")])
    with pytest.raises(portfolio.BadTrade):
        portfolio.add([trade("GONE", "2025-03-03", "sell", shares=11)])


def test_a_ticker_that_nobody_knows_is_doubted_before_it_is_saved(left):
    assert "Nothing trades as GONE now" in portfolio.on_day(trade("GONE"))["why"]


def test_old_shares_do_not_get_the_price_of_the_tickers_new_owner(left):
    portfolio.add([trade(day="2020-01-15", price=340.0, shares=5)])  # its prices begin in 2024
    out = portfolio.view()
    row = out["holdings"][0]
    assert (row["left"], row["price"], row["gain"], row["name"]) == ("other", 340, 0, "AAA")
    assert "AAA has prices only since Jan 1, 2024, so yours was another company." in out["notes"][0]


def test_two_companies_with_one_ticker_are_valued_apart(left):
    old = [trade(day="2020-01-15", price=340.0, shares=5), trade(day="2020-06-15", side="sell", price=350.0, shares=5)]
    portfolio.add([*old, trade(shares=10, price=100.0)])
    out = portfolio.view()
    row = out["holdings"][0]
    assert row["left"] is None and row["shares"] == 10
    portfolio.delete_all()
    portfolio.add([trade(shares=10, price=100.0)])
    assert row["gain"] == pytest.approx(portfolio.view()["holdings"][0]["gain"] + 50)
    assert out["notes"] == []


def test_an_old_sale_is_not_compared_with_the_new_owner(left):
    portfolio.add([trade(day="2020-01-15", price=340.0), trade(day="2020-06-15", side="sell", price=350.0)])
    found = afterwards.view("all")
    assert found["sales"] == [] and found["no_price"] == ["AAA"]
    assert accounts.view("all")["total"]["gain"] == pytest.approx(100)


def test_an_outage_is_not_taken_for_a_company_that_left(left, monkeypatch):
    portfolio.add([trade(), trade("GONE")])
    monkeypatch.setattr(departed, "gone", lambda s: False)
    portfolio._has_no_prices.clear()
    out = portfolio.view()
    assert out["total"] is None and "No price is available for GONE" in out["notes"][0]


# --- How it is told -------------------------------------------------------------------------------


@pytest.fixture
def listed(tmp_path, monkeypatch):
    """Nasdaq's list has KEPT only. Yahoo has the prices in the returned dict, by the age of the price in days."""
    monkeypatch.setattr(departed, "DATA", tmp_path)
    monkeypatch.setattr(market, "tickers", lambda: None)
    feeds.keep(tmp_path / "listed.parquet", pd.DataFrame({"symbol": ["KEPT", "SPY"]}).to_parquet)
    ages = {"SPY": 0}

    def live(symbol):
        if symbol not in ages:
            raise market.DataUnavailable("no price")
        return {"price_time": datetime.now().timestamp() - ages[symbol] * 86400}

    monkeypatch.setattr(market, "live", live)
    departed.gone.clear()
    yield ages
    departed.gone.clear()


def test_what_is_on_the_list_has_not_left(listed):
    assert not departed.gone("KEPT")


def test_what_is_nowhere_has_left(listed):
    assert departed.gone("GONE")


def test_an_old_price_does_not_keep_it_alive(listed):
    listed["GONE"] = 70
    assert departed.gone("GONE")


def test_a_fund_that_the_list_lacks_has_not_left(listed):
    listed["VTSAX"] = 1
    assert not departed.gone("VTSAX")


def test_nothing_is_said_while_yahoo_is_down(listed):
    del listed["SPY"]
    assert not departed.gone("GONE")


def test_nothing_is_said_without_a_new_list(listed, monkeypatch):
    monkeypatch.setattr(market, "is_recent", lambda *_: False)
    assert not departed.gone("GONE")


# --- Practice -------------------------------------------------------------------------------------


def _bought(symbol="GONE", shares=10.0, price=50.0, day="2026-05-01T10:00:00-04:00"):
    with practice._connect() as con:
        con.execute(
            "INSERT INTO orders (symbol, side, shares, placed, status, at, price, filled) "
            "VALUES (?, 'buy', ?, ?, 'filled', ?, ?, ?)",
            (symbol, shares, day, day, price, shares),
        )


@pytest.fixture
def pretend(desk, monkeypatch):  # noqa: F811
    daily, quote = market.daily, watchlist.latest_quote

    def nothing(symbol, *_):
        raise market.DataUnavailable(f"No price for {symbol}.")

    monkeypatch.setattr(market, "daily", lambda s, *a: nothing(s) if s == "GONE" else daily(s, *a))
    monkeypatch.setattr(watchlist, "latest_quote", lambda s: nothing(s) if s == "GONE" else quote(s))
    monkeypatch.setattr(departed, "gone", lambda s: s == "GONE")
    practice.start(10_000)
    return desk


def test_practice_pays_out_shares_of_a_company_that_left(pretend):
    _bought()
    out = practice.view()
    assert out["total"] and out["holdings"] == [] and out["cash"] == 10_000
    assert out["notes"] == ["GONE no longer trades. You were paid $50.00 a share, the last price MMI knows."]
    assert len(practice.view()["trades"]) == 2  # once only
    told = practice.messages("2026-01-01")
    assert [m["title"] for m in told] == ["Practice: GONE no longer trades"]
    pretend.now = at("2026-08-20 12:00")
    assert practice.view()["notes"] == []


def test_an_order_that_can_never_trade_ends(pretend):
    with practice._connect() as con:
        con.execute(
            "INSERT INTO orders (symbol, side, dollars, placed) VALUES ('GONE', 'buy', 100, ?)",
            ("2026-05-01T10:00:00-04:00",),
        )
    out = practice.view()
    assert out["waiting"] == [] and out["failed"][0]["reason"] == "Nothing trades as GONE any more."
    assert out["free"] == 10_000


def test_prices_that_begin_with_the_trade_are_the_same_company():
    close = pd.Series([1.0], index=[pd.Timestamp("2025-01-20")])
    assert not departed.begins_late(close, date(2025, 1, 2)) and departed.begins_late(close, date(2024, 12, 1))


def test_that_it_has_no_prices_is_remembered(left, monkeypatch):
    portfolio.add([trade("GONE", price=50.0)])
    asked, daily = [], market.daily
    monkeypatch.setattr(market, "daily", lambda s, *a: asked.append(s) or daily(s, *a))
    for _ in range(3):
        assert portfolio.own_history("GONE", date(2025, 2, 3))["left"] == "gone"
    assert asked.count("GONE") <= 1


def test_a_source_that_fails_is_asked_again(left, monkeypatch):
    monkeypatch.setattr(departed, "gone", lambda s: False)
    for _ in range(2):
        with pytest.raises(market.DataUnavailable):
            portfolio.own_history("GONE", date(2025, 2, 3))
    monkeypatch.setattr(
        market,
        "daily",
        lambda *a: pd.DataFrame(
            dict.fromkeys(("Open", "High", "Low", "Close"), 1.0), index=pd.bdate_range("2025-01-02", "2025-06-02")
        ),
    )
    assert "left" not in portfolio.own_history("GONE", date(2025, 2, 3))
