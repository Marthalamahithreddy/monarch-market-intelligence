import pytest

from app import alerts, events, journal, portfolio, watchlist


@pytest.fixture
def now(tmp_path, monkeypatch):
    """The latest figures. A test changes them by assigning to the dictionary."""
    values = {"price": 100.0, "debt_change": 20.0, "period_end": "2026-03-31"}
    monkeypatch.setattr(portfolio, "DB", tmp_path / "p.db")
    monkeypatch.setattr(watchlist, "DB", tmp_path / "w.db")
    monkeypatch.setattr(journal, "figures", lambda symbol: values)
    monkeypatch.setattr(watchlist, "view", lambda: {"stocks": [], "moves": []})
    monkeypatch.setattr(events, "view", lambda watched: {"reasons": {}, "filings": []})
    return values


def check() -> list:
    return [c["met"] for c in journal.view()[0]["conditions"]]


def test_a_condition_that_becomes_true_is_sent_without_the_users_own_words(now):
    journal.save("AAA", "My secret plan", [("debt", 100.0), ("price_below", 80.0)])
    assert check() == [False, False]
    assert alerts.pending() == []
    now |= {"debt_change": 103.0, "period_end": "2026-06-30"}
    (alert,) = alerts.pending()
    assert "Debt grew more than 100% in a year" in alert["text"]
    assert "2026-06-30" in alert["text"]
    assert "secret" not in str(alert)


def test_a_condition_already_true_when_written_is_not_news_until_it_happens_again(now):
    journal.save("AAA", "why", [("price_below", 120.0)])
    assert check() == [True]
    assert alerts.pending() == []
    now["price"] = 130.0
    assert check() == [False]
    now["price"] = 110.0
    assert len(alerts.pending()) == 1


def test_an_unknown_figure_neither_raises_nor_clears_a_warning(now):
    journal.save("AAA", "why", [("price_below", 80.0)])
    now["price"] = 70.0
    since = journal.view()[0]["conditions"][0]["met_since"]
    del now["price"]
    after = journal.view()[0]["conditions"][0]
    assert (after["met"], after["met_since"]) == (None, since)


def test_editing_the_words_keeps_the_history_of_a_condition(now):
    journal.save("AAA", "why", [("price_below", 80.0), ("debt", 50.0)])
    now["price"] = 70.0
    (alert,) = alerts.pending()
    journal.save("AAA", "a better why", [("price_below", 80.0)])
    note = journal.view("AAA")[0]
    assert note["text"] == "a better why"
    assert len(note["conditions"]) == 1
    assert [a["id"] for a in alerts.pending()] == [alert["id"]]


def test_figures_come_from_the_newest_report(monkeypatch):
    monkeypatch.setattr(watchlist, "latest_quote", lambda s: {"price": 10.0})
    blank = dict.fromkeys(("operating_margin", "net_margin", "free_cash_flow", "debt", "revenue", "shares"))
    quarters = [
        blank | {"period_end": "2025-09-30", "debt": 50.0, "revenue": 100.0},
        blank | {"period_end": "2026-09-30", "debt": 120.0, "revenue": 90.0, "free_cash_flow": -1.0},
    ]
    annual = [blank | {"period_end": "2025-12-31"}]
    monkeypatch.setattr(journal, "financials", lambda s: {"quarters": quarters, "annual": annual})
    out = journal.figures("AAA")
    assert out["debt_change"] == pytest.approx(140)
    assert out["revenue_change"] == pytest.approx(-10)
    assert "net_margin" not in out
    assert journal.is_met("free_cash_flow", 0, out) is True


def test_a_reason_for_a_sold_stock_is_not_checked_unless_it_is_followed(now, monkeypatch):
    now["debt_change"] = 10.0
    journal.save("AAA", "Low debt", [("debt", 50)])
    now["debt_change"] = 60.0
    monkeypatch.setattr(portfolio, "symbols", lambda: ["AAA"])
    monkeypatch.setattr(portfolio, "held", list)
    assert alerts.proved_wrong("2000-01-01") == []
    monkeypatch.setattr(watchlist, "saved", lambda: (["AAA"], 5))
    assert [c["symbol"] for c in alerts.proved_wrong("2000-01-01")] == ["AAA"]
