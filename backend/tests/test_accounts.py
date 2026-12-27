import random
import sqlite3
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient
from test_portfolio import bars, trade, world  # noqa: F401

from app import accounts, backup, journal, market, portfolio, selling, watchlist
from app.main import app

client = TestClient(app)


@pytest.fixture
def two(world):  # noqa: F811
    """The first account, and one for Mum."""
    return 1, accounts.add("Schwab", "Mum", False)


def value(scope):
    return portfolio.view(accounts.trades(scope))["total"]


def test_trades_from_before_accounts_go_into_the_first_one(world):  # noqa: F811
    with closing(sqlite3.connect(portfolio.DB)) as con, con:
        con.execute(
            """CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, day TEXT NOT NULL,
               side TEXT NOT NULL, shares REAL NOT NULL, price REAL NOT NULL, fee REAL NOT NULL)"""
        )
        con.execute("INSERT INTO trades VALUES (7, 'AAA', '2025-01-15', 'buy', 10, 100, 1)")
    assert portfolio.saved() == [trade(fee=1.0) | {"id": 7, "account": 1}]
    assert accounts.saved() == [{"id": 1, "name": "My account", "owner": "", "retirement": False}]
    assert accounts.view("all")["total"] == accounts.view("1")["total"]


def test_an_old_backup_can_still_be_restored(world):  # noqa: F811
    portfolio.add([trade()])
    with closing(sqlite3.connect(portfolio.DB)) as con, con:
        con.execute("ALTER TABLE trades DROP COLUMN account")
        con.execute("DROP TABLE accounts")
        con.execute("DROP TABLE moves")
    name = backup.make("manual", "Made by you")
    portfolio.delete_all()
    accounts.add("New", "", False)
    backup.restore(backup.content(name))
    assert [a["name"] for a in accounts.saved()] == ["My account"] and len(portfolio.saved()) == 1


def test_each_account_shows_its_own_and_together_they_are_the_whole(world, two):  # noqa: F811
    mine, hers = two
    portfolio.add([trade(shares=10)], mine)
    portfolio.add([trade(shares=5, price=90.0), trade("BBB", shares=4, price=40.0)], hers)
    assert value(str(mine))["value"] == 1000 and value("person:Mum")["value"] == 500 + 200
    out = accounts.view("all")
    assert out["total"]["value"] == 1700 and [p["value"] for p in out["parts"]] == [1000, 700]
    assert sum(p["gain"] for p in out["parts"]) == pytest.approx(out["total"]["gain"])
    assert accounts.view(str(mine))["parts"] == []


def test_an_account_cannot_sell_shares_that_another_holds(two):
    mine, hers = two
    portfolio.add([trade(shares=10)], mine)
    with pytest.raises(portfolio.BadTrade, match="sold than were bought in Schwab"):
        portfolio.add([trade(day="2025-02-03", side="sell", shares=1)], hers)


def test_moved_shares_take_their_history_and_are_not_a_sale(world, two):  # noqa: F811
    mine, hers = two
    world["AAA"] = bars(110.0, dividends={"2025-06-02": 1.0})
    portfolio.add([trade(shares=10, price=100.0, fee=2.0)], mine)
    before = value("all")
    accounts.move("AAA", date(2025, 9, 1), 4, mine, hers)
    assert value("all") == before
    (part,) = portfolio.view(accounts.trades(str(hers)))["holdings"]
    assert (part["shares"], part["average_cost"], part["dividends"]) == (4, pytest.approx(100.2), pytest.approx(4))
    assert part["gain"] == pytest.approx(4 * 110 + 4 - 400.8)
    portfolio.add([trade(day="2025-10-01", side="sell", shares=4, price=110.0)], hers)
    with pytest.raises(portfolio.BadTrade):  # only 6 are left here
        portfolio.add([trade(day="2025-10-01", side="sell", shares=7)], mine)
    with pytest.raises(portfolio.BadTrade, match="sold"):  # they have been sold since
        accounts.undo_move(portfolio.moves()[0]["id"])


def test_more_than_is_held_cannot_be_moved(two):
    mine, hers = two
    portfolio.add([trade(shares=10)], mine)
    for shares, day in ((11, date(2025, 9, 1)), (1, date(2025, 1, 2)), (0, date(2025, 9, 1)), (1, date(2999, 1, 1))):
        with pytest.raises(portfolio.BadTrade):
            accounts.move("AAA", day, shares, mine, hers)
    with pytest.raises(portfolio.BadTrade, match="two different"):
        accounts.move("AAA", date(2025, 9, 1), 1, mine, mine)
    assert portfolio.moves() == []


def test_a_move_before_a_split_counts_in_the_shares_of_its_day(world, two):  # noqa: F811
    mine, hers = two
    world["AAA"] = bars(25.0, splits={"2025-06-10": 4.0})
    portfolio.add([trade(shares=10, price=100.0)], mine)
    accounts.move("AAA", date(2025, 3, 3), 5, mine, hers)
    accounts.move("AAA", date(2025, 9, 1), 5, mine, hers)
    held = {i: portfolio.view(accounts.trades(str(i)))["holdings"][0]["shares"] for i in two}
    assert held == {mine: pytest.approx(15), hers: pytest.approx(25)}


def test_the_accounts_always_add_up_to_the_whole(world, two):  # noqa: F811
    """Hundreds of random trades and moves, with splits, dividends and fees."""
    world["AAA"] = bars(37.0, splits={"2025-03-03": 3.0, "2025-08-01": 0.5}, dividends={"2025-05-01": 0.3})
    ids = [*two, accounts.add("Third", "", True)]
    days = [d.date() for d in portfolio.pd.bdate_range("2025-01-02", "2026-03-31")]
    for seed in range(12):
        portfolio.delete_all()
        rng, done = random.Random(seed), 0
        for day in sorted(rng.sample(days, 25)):
            kind, a, n = rng.random(), rng.choice(ids), round(rng.uniform(0.1, 9), 4)
            try:
                if kind < 0.5:
                    portfolio.add([trade(day=str(day), shares=n, price=rng.uniform(20, 60), fee=rng.random())], a)
                elif kind < 0.7:
                    portfolio.add([trade(day=str(day), side="sell", shares=n, price=40.0, fee=0.5)], a)
                else:
                    accounts.move("AAA", day, n, a, rng.choice([i for i in ids if i != a]))
                done += 1
            except portfolio.BadTrade:
                pass
        out = accounts.view("all")
        assert done >= 8 and out["total"]
        for key in ("value", "gain", "day_change"):
            assert sum(p[key] for p in out["parts"]) == pytest.approx(out["total"][key], abs=0.02), (seed, key)
        assert sum(t["fee"] for t in accounts._all_trades()) == pytest.approx(sum(t["fee"] for t in portfolio.saved()))


def test_trades_in_the_wrong_account_can_be_put_right(two):
    mine, hers = two
    portfolio.add([trade(shares=10), trade(day="2025-02-03", side="sell", shares=4), trade("BBB", price=50.0)], mine)
    assert accounts.correct("AAA", mine, hers) == 2
    assert {t["symbol"]: t["account"] for t in portfolio.saved()} == {"AAA": hers, "BBB": mine}
    with pytest.raises(portfolio.BadTrade, match="no trades in AAA"):
        accounts.correct("AAA", mine, hers)


def test_the_sell_check_counts_the_oldest_shares_of_one_account(world, two, monkeypatch):  # noqa: F811
    mine, hers = two
    monkeypatch.setattr(selling, "_coming", lambda s, d: [])
    monkeypatch.setattr(journal, "view", lambda s=None: [])
    portfolio.add([trade(day="2024-02-01", shares=10, price=50.0)], mine)
    portfolio.add([trade(day="2024-03-01", shares=20, price=90.0)], hers)
    every = selling.check("AAA", None)
    assert every["account"] == hers and [a["shares"] for a in every["accounts"]] == [20, 10]
    assert every["sale"]["gain"] == pytest.approx(200)
    own = selling.check("AAA", 5, str(mine))
    assert own["sale"]["gain"] == pytest.approx(250) and len(own["accounts"]) == 1
    with pytest.raises(portfolio.BadTrade, match="You own 10 shares of AAA in My account"):
        selling.check("AAA", 11, str(mine))


def test_a_purchase_in_another_account_counts_for_the_rule_about_losses(world, two, monkeypatch):  # noqa: F811
    mine, hers = two
    monkeypatch.setattr(selling, "_coming", lambda s, d: [])
    monkeypatch.setattr(journal, "view", lambda s=None: [])
    portfolio.add([trade(day="2024-02-01", shares=10, price=150.0)], mine)
    portfolio.add([trade(day="2026-06-30")], hers)

    class June(portfolio.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 7, 1, 12, tzinfo=tz)

    monkeypatch.setattr(selling, "datetime", June)
    assert selling.check("AAA", None, str(mine))["sale"]["bought_lately"] == "2026-06-30"


def test_only_an_empty_account_can_be_deleted(two):
    mine, hers = two
    portfolio.add([trade()], hers)
    with pytest.raises(portfolio.BadTrade, match="still has trades"):
        accounts.delete(hers)
    assert accounts.delete(mine) and [a["id"] for a in accounts.saved()] == [hers]
    portfolio.add([trade("BBB", price=50.0)])  # the first account that is left
    assert {t["account"] for t in portfolio.saved()} == {hers}
    with pytest.raises(portfolio.BadTrade, match="only account"):
        accounts.delete(hers)


def test_names(two):
    with pytest.raises(portfolio.BadTrade, match="already have"):
        accounts.add(" schwab ", "", False)
    with pytest.raises(portfolio.BadTrade, match="a name"):
        accounts.add("  ", "", False)
    accounts.change(accounts.add("Roth", "mum", True), "Roth IRA", "mum", True)
    assert [(a["name"], a["owner"], a["retirement"]) for a in accounts.saved()][1:] == [
        ("Schwab", "Mum", False),
        ("Roth IRA", "Mum", True),
    ]
    with pytest.raises(market.DataUnavailable):
        accounts.within("person:Nobody")


def test_deleting_one_accounts_trades_leaves_the_others(two):
    mine, hers = two
    portfolio.add([trade()], mine)
    portfolio.add([trade()], hers)
    assert client.delete(f"/api/portfolio?in={hers}").status_code == 204
    assert [t["account"] for t in portfolio.saved()] == [mine]
    accounts.move("AAA", date(2025, 9, 1), 4, mine, hers)
    assert client.delete(f"/api/portfolio?in={mine}").status_code == 422  # Schwab's shares came from here
    assert client.delete("/api/portfolio").status_code == 204 and portfolio.moves() == []


def test_a_file_goes_into_the_chosen_account_and_says_if_it_is_in_another(two):
    mine, hers = two
    text = "date,symbol,side,shares,price\n2025-01-15,AAA,buy,1,100\n"

    def look(account):
        return client.put(f"/api/portfolio/file?account={account}", content=text).json()

    first = look(mine)
    assert (len(first["trades"]), first["elsewhere"]) == (1, 0) and portfolio.saved() == []
    body = {"trades": first["trades"], "account": mine}
    assert client.post("/api/portfolio/import", json=body).status_code == 204
    assert [(t["kind"], look(mine)["elsewhere"]) for t in look(mine)["trades"]] == [("same", 0)]
    assert ([t["kind"] for t in look(hers)["trades"]], look(hers)["elsewhere"]) == (["new"], 1)
    assert client.get(f"/api/portfolio/copy?in={mine}").text.count("AAA") == 1


def test_the_web_routes(two):
    mine, hers = two
    body = {"symbol": "aaa", "day": "2025-01-15", "side": "buy", "shares": 10, "price": 100, "account": hers}
    assert client.post("/api/portfolio/trades", json=body).status_code == 204
    assert client.post("/api/portfolio/trades", json=body | {"account": 99}).status_code == 422
    move = {"symbol": "AAA", "day": "2025-09-01", "shares": 3, "source": hers, "target": mine}
    assert client.post("/api/portfolio/moves", json=move).status_code == 204
    said = client.get(f"/api/portfolio?in={mine}").json()
    assert said["trades"] == [] and said["holdings"][0]["shares"] == 3 and len(said["moves"]) == 1
    assert client.delete(f"/api/portfolio/moves/{said['moves'][0]['id']}").status_code == 204
    assert client.delete("/api/portfolio/moves/99").status_code == 404
    assert client.get("/api/portfolio?in=person:Nobody").status_code == 404
    assert client.post("/api/accounts", json={"name": "Roth", "retirement": True}).status_code == 201
    assert client.put("/api/accounts/99", json={"name": "X"}).status_code == 404


def test_removing_a_stock_leaves_the_others_and_other_accounts(two):
    mine, hers = two
    portfolio.add([trade(), trade(day="2025-03-03", side="sell", shares=4), trade(symbol="BBB")], mine)
    portfolio.add([trade()], hers)
    assert client.delete(f"/api/portfolio/stocks/aaa?in={mine}").status_code == 204
    assert [(t["symbol"], t["account"]) for t in portfolio.saved()] == [("BBB", mine), ("AAA", hers)]
    assert client.delete(f"/api/portfolio/stocks/AAA?in={mine}").status_code == 404
    accounts.move("AAA", date(2025, 9, 1), 4, hers, mine)
    for one in two:  # its shares are in both accounts, so neither can forget them alone
        answer = client.delete(f"/api/portfolio/stocks/AAA?in={one}")
        assert answer.status_code == 422 and "Everything together" in answer.json()["detail"]
    assert client.delete("/api/portfolio/stocks/AAA").status_code == 204
    assert [t["symbol"] for t in portfolio.saved()] == ["BBB"] and portfolio.moves() == []


def test_the_last_day_is_the_same_for_every_account(world, two, monkeypatch):  # noqa: F811
    """Bitcoin alone in an account has a price from Sunday, and shares elsewhere one from Friday."""
    plain = watchlist.latest_quote
    later = {"BTC-USD": 2 * 86400, "BBB": -86400}
    monkeypatch.setattr(
        watchlist, "latest_quote", lambda s: plain(s) | {"price_time": plain(s)["price_time"] + later.get(s, 0)}
    )
    world["BTC-USD"] = bars(1000.0)
    portfolio.add([trade(shares=10), trade("BBB", shares=5, price=50.0)], two[0])
    portfolio.add([trade("BTC-USD", shares=1, price=1000.0)], two[1])
    out = accounts.view("all")
    assert [p["day_change"] for p in out["parts"]] == [pytest.approx(1000 - 1000 / 1.01)] * 2
    assert out["total"]["day_change"] == pytest.approx(2 * (1000 - 1000 / 1.01)) and out["today"]["late"] == ["BBB"]
