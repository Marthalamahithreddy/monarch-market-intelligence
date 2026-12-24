"""Bitcoin, Ether and gold, which have a price, and what the user types in by hand."""

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from test_import import HEAD
from test_portfolio import bars, brief, trade, world  # noqa: F401

from app import accounts, backup, funds, main, market, own, portfolio, selling

client = TestClient(main.app)
COIN = "BTC-USD"
CASH = {"account": 1, "kind": "cash", "name": "", "value": 2500.0, "day": "2026-06-30"}


@pytest.fixture
def coins(world):  # noqa: F811
    world |= {COIN: bars(50_000.0), "GC=F": bars(3_000.0), "BTC": bars(22.0)}
    return world


def coin(**change):
    return trade(**{"symbol": COIN, "shares": 0.5, "price": 40_000.0} | change)


def test_bitcoin_and_gold_are_valued_like_shares_and_named(coins):
    portfolio.add([trade(), coin(), trade("GC=F", shares=2, price=2_500.0)])
    out = portfolio.view()
    assert out["total"]["value"] == 1_000 + 25_000 + 6_000 and out["total"]["gain"] == 5_000 + 1_000
    assert [(h["name"], h["kind"], h["sector"]) for h in out["holdings"]] == [
        ("Bitcoin", "crypto", "Crypto"),
        ("Gold", "gold", "Gold"),
        ("AAA", "share", "Tech"),
    ]


def test_a_tiny_part_of_a_bitcoin_still_counts(coins):
    portfolio.add([coin(shares=0.00005)])  # worth $2.50, but under the limit for shares
    assert portfolio.view()["holdings"][0]["value"] == pytest.approx(2.5)
    with pytest.raises(portfolio.BadTrade, match="more Bitcoin would be sold than was bought"):
        portfolio.add([coin(day="2025-02-03", side="sell", shares=0.0001)])
    assert selling.check(COIN, None)["sale"]["shares"] == pytest.approx(0.00005)
    portfolio.add([coin(day="2025-02-03", side="sell", shares=0.00005)])
    assert portfolio.view()["holdings"] == []


def test_the_background_checks_only_look_up_stocks_and_funds(coins):
    portfolio.add([trade(), coin(), trade("GC=F", price=2_500.0)])
    assert portfolio.held() == portfolio.symbols() == ["AAA"]


@pytest.mark.parametrize(("symbol", "says"), [("SPAXX", "counts as cash"), ("DOGE-USD", "Bitcoin and Ether")])
def test_what_has_no_reliable_price_is_sent_to_the_other_list(symbol, says):
    with pytest.raises(portfolio.BadTrade, match=says):
        trade(symbol)


def test_a_file_that_calls_bitcoin_btc_is_understood(coins):
    text = HEAD + "2025-01-15,BTC,buy,0.1,49500\n2025-01-15,BTC,buy,10,22\n2025-01-15,VMFXX,buy,500,1\n"
    found = portfolio.look(text.encode())
    assert [t["symbol"] for t in found["trades"]] == [COIN, "BTC"] and all(not t["why"] for t in found["trades"])
    assert len(found["problems"]) == 1 and found["problems"][0].startswith("VMFXX: a money-market fund")
    portfolio.add([coin(shares=0.1), trade("GC=F", price=2_900.0)])
    copy = portfolio.look(portfolio.as_csv(portfolio.saved()).encode())
    assert [t["kind"] for t in copy["trades"]] == ["same", "same"]


def test_a_weekend_is_a_normal_day_for_bitcoin(coins):
    days = pd.date_range("2024-01-01", "2026-06-30")
    coins[COIN] = bars(50_000.0).reindex(days, method="ffill")
    found = portfolio.look((HEAD + f"2025-01-18,{COIN},buy,1,50000\n2025-01-18,AAA,buy,1,100\n").encode())
    assert [t["why"] for t in found["trades"]] == [None, "The market was closed that day."]
    portfolio.add([trade(), coin(day="2025-01-18", shares=1)])
    curve = portfolio.view()["curve"]
    assert {c["date"]: c["value"] for c in curve}["2025-01-19"] == 51_000 and curve[-1]["value"] == 51_000


def test_gold_and_bitcoin_are_not_companies_inside_the_portfolio(monkeypatch):
    held = [{"symbol": "FUND", "name": "F", "weight": 40.0, "kind": "share"}]
    held.append({"symbol": COIN, "name": "Bitcoin", "weight": 60.0, "kind": "crypto"})
    monkeypatch.setattr(market, "profile", lambda s: {"fund": True})
    monkeypatch.setattr(funds, "_ready", lambda s: [])
    monkeypatch.setattr(funds, "look_through", lambda h, _: {"other": 1.0, "seen": [x["symbol"] for x in h]})
    assert funds.of_portfolio(held) == {"other": 61.0, "seen": ["FUND"]}


def test_the_web_takes_gold_and_says_what_a_sale_of_it_is(coins):
    body = {"symbol": "GC=F", "day": "2025-01-15", "side": "buy", "shares": 2, "price": 2500}
    assert client.post("/api/portfolio/trades", json=body).status_code == 204
    said = client.get("/api/portfolio/sell/GC%3DF").json()
    assert (said["name"], said["kind"], said["sale"]["gain"], said["coming"]) == ("Gold", "gold", 1000, [])
    assert client.get("/api/portfolio/sell/GC%3DF?shares=9").json()["detail"] == "You own 2 ounces of gold."
    assert client.get("/api/portfolio/income").json() is None


def test_cash_and_other_things_stay_out_of_the_returns(coins):
    portfolio.add([trade()])
    before = accounts.view("all")
    assert (before["own"], before["together"]) == ([], 1_000)
    assert client.post("/api/portfolio/own", json=CASH).status_code == 201
    house = {**CASH, "kind": "property", "name": " My  flat ", "value": 200_000}
    assert client.post("/api/portfolio/own", json=house).status_code == 201
    after = client.get("/api/portfolio").json()
    assert after["total"] == before["total"] and after["together"] == 203_500
    assert [(x["name"], x["value"], x["day"]) for x in after["own"]] == [
        ("My flat", 200_000, "2026-06-30"),
        ("Cash", 2_500, "2026-06-30"),
    ]
    first = after["own"][1]["id"]
    assert client.put(f"/api/portfolio/own/{first}", json={**CASH, "value": 0}).status_code == 204
    assert client.get("/api/portfolio").json()["together"] == 201_000
    assert client.delete(f"/api/portfolio/own/{first}").status_code == 204
    assert client.delete(f"/api/portfolio/own/{first}").status_code == 404


def test_each_account_has_its_own_things(coins):
    hers = accounts.add("Schwab", "Mum", False)
    own.add({**CASH, "account": hers, "day": date(2026, 6, 30)})
    assert accounts.view(str(hers))["together"] == 2_500 and accounts.view("1")["own"] == []
    assert [p["own"] for p in accounts.view("all")["parts"]] == [0, 2_500]
    with pytest.raises(portfolio.BadTrade, match="still has cash"):
        accounts.delete(hers)


def test_a_missing_price_leaves_the_whole_unknown(coins):
    portfolio.add([trade()])
    own.add({**CASH, "day": date(2026, 6, 30)})
    del coins["AAA"]
    assert accounts.view("all")["together"] is None


@pytest.mark.parametrize(
    "bad",
    [{"value": -1}, {"value": 1e13}, {"day": "2999-01-01"}, {"account": 9}, {"kind": "boat"}]
    + [{"kind": "other", "name": "  "}],
)
def test_impossible_things_are_refused(bad):
    assert client.post("/api/portfolio/own", json=CASH | bad).status_code == 422 and own.saved() == []


def test_a_backup_holds_them(coins):
    own.add({**CASH, "day": date(2026, 6, 30)})
    name = backup.make("manual", "Made by you")
    own.delete(own.saved()[0]["id"])
    assert backup.restore(backup.content(name))["counts"]["own"] == 1 and len(own.saved()) == 1
    assert brief(portfolio.saved()) == []


def test_everything_is_split_into_kinds(coins, monkeypatch):
    kinds = {"AAA": {"sector": "Tech", "fund": False}, "BBB": {"sector": None, "fund": True}, "SPY": {"sector": None}}
    monkeypatch.setattr(market, "profile", lambda s: kinds[s])
    coins["SPY"] = bars(100.0)
    portfolio.add([trade(), trade("BBB", shares=20, price=50.0), trade("SPY", shares=1), coin(shares=0.01)])
    for kind, value in (("cash", 1_000), ("crypto", 400), ("property", 5_000)):
        own.add({**CASH, "kind": kind, "name": "x", "value": value, "day": date(2026, 6, 30)})
    out = accounts.view()
    # Coins typed in by hand count with the Bitcoin that has a price. What cannot be told apart is not guessed.
    assert {p["group"]: p["value"] for p in out["split"]} == {
        **{"property": 5_000, "stock": 1_000, "fund": 1_000, "cash": 1_000, "crypto": 900},
        "unknown": 100,
    }
    assert sum(p["value"] for p in out["split"]) == out["together"]
    assert sum(p["weight"] for p in out["split"]) == pytest.approx(100)
    # Of 4,000 without the home: AAA is 25%, crypto 22.5%. The fund is as large, but holds many companies.
    assert [(x["group"], x["name"], x["weight"]) for x in out["large"]] == [
        ("stock", "AAA", 25),
        ("crypto", None, 22.5),
    ]
    own.add({**CASH, "value": 10_000, "day": date(2026, 6, 30)})
    assert accounts.view()["large"] == []


def test_only_cash_is_still_a_whole(coins):
    own.add({**CASH, "day": date(2026, 6, 30)})
    out = accounts.view()
    assert out["split"] == [{"group": "cash", "value": 2_500, "weight": 100}] and out["large"] == []
    own.change(out["own"][0]["id"], {**CASH, "value": 0, "day": date(2026, 6, 30)})
    assert accounts.view()["split"] == accounts.view()["large"] == []


def test_the_index_to_compare_with_can_be_chosen(coins):
    coins |= {"QQQ": bars(200.0), "DIA": bars(300.0)}
    coins["QQQ"].loc["2025-06-02":, ["Close", "High", "Low"]] = 300.0
    portfolio.add([trade(price=90.0)])
    asked = {a: client.get(f"/api/portfolio?against={a}").json() for a in ("sp500", "nasdaq", "dow")}
    assert [a["market"]["name"] for a in asked.values()] == [n for _, n in portfolio.AGAINST.values()]
    assert [a["market"]["value"] for a in asked.values()] == pytest.approx([900, 1_350, 900])
    assert asked["nasdaq"]["curve"][-1]["market"] == 1_350 and asked["nasdaq"]["total"] == asked["dow"]["total"]
    assert client.get("/api/portfolio?against=other").status_code == 422


def test_a_fund_that_started_later_is_not_compared(coins):
    coins["DIA"] = bars(300.0).loc["2025-06-02":]
    portfolio.add([trade()])
    found = accounts.view("all", "dow")
    assert (found["market"]["value"], found["market"]["why"]) == (None, "late")
    assert found["curve"][-1]["market"] is None and found["total"]["value"] == 1_000
