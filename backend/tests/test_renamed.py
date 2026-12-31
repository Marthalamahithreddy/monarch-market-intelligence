"""Companies that changed their ticker."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import backup, departed, journal, market, origins, portfolio, practice, pricealerts, renamed, rivals, watchlist
from app.main import app
from tests.test_departed import _bought, pretend  # noqa: F401
from tests.test_portfolio import trade, world  # noqa: F401
from tests.test_practice import world as desk  # noqa: F401

client = TestClient(app)


def line(ticker, cik, name="Meta Platforms, Inc."):
    return {"ticker": ticker, "cik": cik, "name": name}


@pytest.fixture
def sec(monkeypatch):
    """The SEC's list, which a test can change. Every ticker on it trades."""
    listed = [line("AAA", 1), line("BBB", 2, "Bee"), line("BBB-PA", 2, "Bee"), line("SPY", 3)]
    monkeypatch.setattr(renamed, "sec_identity", lambda: "Test test@example.com")
    monkeypatch.setattr(renamed, "_listed", lambda: listed)
    monkeypatch.setattr(renamed, "_trades_well", lambda s: True)
    monkeypatch.setattr(origins, "_ask", lambda *a, **k: [])
    monkeypatch.setattr(backup, "before", lambda why: None)
    return listed


def save_everywhere(symbol):
    with watchlist._connect() as con:
        con.execute("INSERT INTO stocks VALUES (?)", (symbol,))
        con.execute("INSERT INTO members VALUES (1, ?)", (symbol,))
    with journal._connect() as con:
        con.execute("INSERT INTO notes VALUES (?, 'Why I bought it', '2026-01-02')", (symbol,))
    with pricealerts._connect() as con:
        con.execute(
            "INSERT INTO price_alerts (symbol, price, rises, made, checked) VALUES (?, 1, 1, '2026-01-02', '')",
            (symbol,),
        )
    rivals.save("Two", [symbol, "BBB"])


def test_everything_moves_along_with_the_company(world, sec):  # noqa: F811
    world["NEW"] = world["AAA"]
    portfolio.add([trade(), trade("BBB", price=50.0)])
    save_everywhere("AAA")
    assert renamed.follow() == []  # learns the numbers
    sec[0] = line("NEW", 1)
    assert [(c["old"], c["new"]) for c in renamed.follow()] == [("AAA", "NEW")]
    assert {t["symbol"] for t in portfolio.saved()} == {"NEW", "BBB"}
    assert watchlist.saved()[0] == ["NEW"] and journal._connect().execute("SELECT symbol FROM notes").fetchall() == [
        ("NEW",)
    ]
    assert [a["symbol"] for a in pricealerts.waiting()] == ["NEW"] and rivals.saved()[0]["symbols"] == ["NEW", "BBB"]
    assert portfolio.view()["notes"][0] == "AAA trades as NEW now, so MMI changed it for you."
    assert [m["title"] for m in renamed.messages("2026-01-01")] == ["AAA is NEW now"]
    assert renamed.follow() == []  # once only


def test_another_share_of_the_same_company_is_no_new_ticker(world, sec):  # noqa: F811
    portfolio.add([trade("BBB", price=50.0)])
    renamed.follow()
    del sec[1]
    assert renamed.follow() == [] and portfolio.saved()[0]["symbol"] == "BBB"


def test_nothing_moves_before_the_new_ticker_trades_or_without_a_contact(world, sec, monkeypatch):  # noqa: F811
    portfolio.add([trade()])
    renamed.follow()
    sec[0] = line("NEW", 1)
    monkeypatch.setattr(renamed, "_trades_well", lambda s: False)
    assert renamed.follow() == []
    monkeypatch.setattr(renamed, "sec_identity", lambda: None)
    assert renamed.follow() == [] and portfolio.saved()[0]["symbol"] == "AAA"


def test_a_second_note_loses_no_words(world, sec):  # noqa: F811
    with journal._connect() as con:
        con.executemany("INSERT INTO notes VALUES (?, ?, '2026-01-02')", [("AAA", "old"), ("NEW", "new")])
    with watchlist._connect() as con:
        con.executemany("INSERT INTO stocks VALUES (?)", [("AAA",), ("NEW",)])
    renamed._move("AAA", "NEW")
    assert {n[1] for n in journal._connect().execute("SELECT * FROM notes")} == {"old", "new"}
    assert watchlist.saved()[0] == ["NEW"]


def test_practice_does_not_pay_out_a_company_that_only_changed_its_ticker(pretend, sec, monkeypatch):  # noqa: F811
    monkeypatch.setattr(departed, "gone", lambda s: False)
    sec.append(line("GONE", 9))
    pretend.price["GONE"] = lambda t: 50.0
    monkeypatch.setattr(market, "daily", pretend.daily)
    monkeypatch.setattr(watchlist, "latest_quote", pretend.quote)
    _bought()
    renamed.follow()
    pretend.price["NEW"] = pretend.price.pop("GONE")
    sec[-1] = line("NEW", 9)
    monkeypatch.setattr(departed, "gone", lambda s: s == "GONE")
    out = practice.view()
    assert [(h["symbol"], h["shares"]) for h in out["holdings"]] == [("NEW", 10)] and out["total"]
    assert out["notes"][0] == "GONE trades as NEW now, so MMI changed it for you."


# --- Old trades -----------------------------------------------------------------------------------


@pytest.fixture
def facebook(world, sec, monkeypatch):  # noqa: F811
    """AAA was the ticker of a company that is NEW today. Something else has traded as AAA since 2025."""
    world["NEW"] = world["AAA"]
    world["AAA"] = world["BBB"]["2025-06-26":]
    hits = [{"_id": "0001:aaa-20241231.htm", "_source": {"ciks": ["0000000001"]}}] * 3
    hits += [{"_id": "0002:zzz-20241231.htm", "_source": {"ciks": ["0000000007"]}}] * 9
    monkeypatch.setattr(origins, "_ask", lambda *a, **k: hits)
    monkeypatch.setattr(origins, "_ticker", lambda cik: {1: "NEW"}.get(cik))
    return hits


def test_old_trades_get_the_ticker_of_today(facebook):
    portfolio.add([trade(day="2024-03-04"), trade(day="2026-03-04", price=50.0)])
    renamed.settle()
    assert [(t["symbol"], t["day"]) for t in portfolio.saved()] == [("NEW", "2024-03-04"), ("AAA", "2026-03-04")]
    assert portfolio.view()["notes"] == ["AAA trades as NEW now, so MMI changed it for you."]


def test_a_price_that_does_not_fit_changes_nothing(facebook):
    portfolio.add([trade(day="2024-03-04"), trade(day="2024-04-04", price=300.0)])
    assert renamed.settle() == [] and {t["symbol"] for t in portfolio.saved()} == {"AAA"}


def test_two_companies_that_fit_alike_change_nothing(facebook):
    facebook += [{"_id": "0003:aaa-10k.htm", "_source": {"ciks": ["8"]}}]
    facebook += [{"_id": "0003:aaa-1.htm", "_source": {"ciks": ["8"]}}] * 2
    portfolio.add([trade(day="2024-03-04")])
    assert renamed.settle() == []


def test_a_typed_trade_says_so_and_is_saved_under_the_new_ticker(facebook):
    body = {"symbol": "AAA", "day": "2024-03-04", "side": "buy", "shares": 3, "price": 100, "fee": 0}
    said = client.post("/api/portfolio/trades/check", json=body).json()
    assert said["why"] == "AAA trades as NEW now, so MMI saves it under NEW." and said["close"] == 100
    assert client.post("/api/portfolio/trades", json=body).status_code == 204
    assert [t["symbol"] for t in portfolio.saved()] == ["NEW"]


def test_a_file_from_the_broker_is_not_added_twice(facebook):
    portfolio.add([{**trade(day="2024-03-04"), "symbol": "NEW"}])
    found = portfolio.look(b"date,symbol,side,shares,price\n2024-03-04,AAA,buy,10,100\n2024-03-05,AAA,buy,1,100\n")
    assert [(t["symbol"], t["kind"]) for t in found["trades"]] == [("NEW", "same"), ("NEW", "new")]
    assert found["problems"] == ["AAA trades as NEW now, so its trades are listed under NEW."]


def test_a_ticker_that_leads_nowhere_is_not_asked_about_again_soon(facebook, monkeypatch):
    asked = []
    monkeypatch.setattr(renamed, "_filer", lambda s, d: asked.append((s, d)))
    portfolio.add([trade(day="2024-03-04")])
    renamed.settle()
    renamed.settle()
    assert asked == [("AAA", date(2024, 3, 4))]
