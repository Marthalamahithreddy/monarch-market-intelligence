"""Messages about new reports: only by the user's own rules, once, and not before the figures on debt are there."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import alerts, changes, events, market, newreports, notices, watchlist
from app.main import app

client = TestClient(app)
ALL = {"tell": True, "debt": 25, "figures": 25, "claims": True, "own": True}
URL = "https://www.sec.gov/new"


def figure(pct: float | None = 60.0, now: str = "$16 million", before: str = "$10 million") -> dict:
    return {"now": now, "before": before, "by": 0.4, "pct": pct, "sentence": f"We could borrow {now}."}


def report(form: str = "10-K", figures=(), **more) -> dict:
    now = {"form": form, "filed": "2026-02-01", "period_end": "2025-12-31", "url": URL}
    return {"now": now, "before": {"url": "https://www.sec.gov/old"}, "sections": [{"figures": list(figures)}], **more}


def owed(now: float, before: float | None, date: str = "2025-12-31", currency: str = "USD") -> dict:
    other = [{"until": f"{y}-12-28", "amount": 1e9, "before": 1e9} for y in (2027, 2028, 2029)]
    years = [{"until": "2026-12-28", "amount": now, "before": before}, *other]
    return {"now": None, "currency": currency, "by_year": {"date": date, "years": years}}


def first(found: dict | None) -> str | None:
    return found and found["text"].split("\n")[0]


def test_the_first_line_says_it_all_and_the_rest_quotes_the_company():
    gone = [{"before": "We are the leader.", "now": None, "first": True}]
    own = [{"name": "Adjusted EBITDA", "added": ["impairment"], "gone": [], "pairs": []}]
    of = report(figures=[figure(), figure(None, "July 2030", "July 2029")], boasts=gone, measures=own)
    found = newreports.about("ENB", of, owed(8.99e9, 4.7e9, currency="CAD"), ALL)
    assert found["title"] == "ENB: what moved in its annual report" and not found["waits"]
    assert first(found) == (
        "Debt due in 2026: CAD 8.99 billion, after CAD 4.70 billion in the report before. "
        "Two figures in its text moved. One claim is gone. One own figure counts something else."
    )
    assert '$16 million, after $10 million: "We could borrow $16 million."' in found["text"]
    assert 'No longer says: "We are the leader."' in found["text"]
    assert "Adjusted EBITDA now also names impairment." in found["text"] and found["text"].endswith(URL)


@pytest.mark.parametrize(
    ("now", "before", "said"),
    [
        (2.0e9, 1.0e9, "Debt due in 2026: $2.00 billion, after $1.00 billion in the report before."),
        (1.2e9, 1.0e9, None),  # less than 25%
        (0.02e9, 0.01e9, None),  # twice as much of very little
        (2.0e9, 0.0, "Debt due in 2026: $2.00 billion, after nothing in the report before."),
        (0.0, 2.0e9, "Debt due in 2026: nothing, after $2.00 billion in the report before."),
        (2.0e9, None, None),
    ],
)
def test_debt_counts_from_the_chosen_size(now, before, said):
    assert first(newreports.about("KO", report(), owed(now, before), ALL)) == said


def test_what_is_off_or_too_small_brings_no_message():
    of = report(
        figures=[figure(-20.0)], boasts=[{"before": "We lead."}], measures=[{"name": "A", "added": ["b"], "gone": []}]
    )
    nothing = ALL | {"debt": None, "claims": False, "own": False}
    assert newreports.about("KO", of, owed(2e9, 1e9), nothing) is None
    assert first(newreports.about("KO", of, None, nothing | {"figures": 10})) == "One figure in its text moved."
    assert newreports.about("KO", of, None, nothing | {"figures": None}) is None


def test_quarterly_reports_do_not_repeat_the_debt_of_the_annual_one():
    assert newreports.about("KO", report("10-Q"), owed(2e9, 1e9, "2024-12-31"), ALL) is None


@pytest.fixture
def filed(monkeypatch):
    """KO is followed and filed a report an hour ago."""
    monkeypatch.setattr(watchlist, "latest_quote", lambda _: {"price": 70.0})
    watchlist.add("KO")
    state = {"at": datetime.now(market.NY) - timedelta(hours=1), "report": report(figures=[figure()]), "debt": None}
    state["asked"] = []

    def filings(symbol):
        state["asked"].append(symbol)
        return [{"id": "1-26-1", "form": "10-K", "accepted": state["at"].isoformat(), "url": URL}]

    def compared(symbol):
        return {"symbol": symbol, "reports": [state["report"]]}

    compared.clear = lambda: None
    monkeypatch.setattr(events, "filings", filings)
    monkeypatch.setattr(changes, "changes", compared)
    monkeypatch.setattr(newreports, "financials", lambda symbol: {"debt_due": state["debt"]})
    monkeypatch.setattr(alerts, "pending", list)
    monkeypatch.setattr(alerts, "channels", dict)
    return state


def titles() -> list[str]:
    return [n["title"] for n in notices.view()["items"] if n["kind"] == "report"]


def test_it_is_off_until_the_user_turns_it_on_and_then_tells_once(filed):
    alerts.run()
    assert titles() == [] and filed["asked"] == []
    newreports.choose(ALL)
    alerts.run()
    alerts.run()
    assert titles() == ["KO: what moved in its annual report"]
    assert [n["id"] for n in notices.unseen()["own"]] == ["report 1-26-1"]


def test_it_waits_a_day_for_the_figures_on_debt(filed):
    newreports.choose(ALL)
    filed["debt"] = owed(2e9, 1e9, "2024-12-31")
    since = (datetime.now(market.NY) - timedelta(days=4)).date().isoformat()
    assert newreports.messages({"KO"}, since) == []
    filed["at"] -= timedelta(days=1)
    assert first(newreports.messages({"KO"}, since)[0]) == "One figure in its text moved."
    filed["at"] -= timedelta(days=5)
    assert newreports.messages({"KO"}, since) == []


def test_an_answer_from_before_the_report_is_not_taken_for_it(filed):
    newreports.choose(ALL)
    filed["report"]["now"]["url"] = "https://www.sec.gov/last-year"
    assert newreports.messages({"KO"}, "2000-01-01") == []


def test_one_company_that_fails_does_not_hold_back_the_others(filed, monkeypatch):
    newreports.choose(ALL)
    good = changes.changes

    def compared(symbol):
        if symbol == "BAD":
            raise ValueError
        return good(symbol)

    compared.clear = lambda: None
    monkeypatch.setattr(changes, "changes", compared)
    assert [m["symbol"] for m in newreports.messages({"BAD", "KO"}, "2000-01-01")] == ["KO"]


def test_the_page_can_save_the_rules_and_try_them(filed):
    assert client.get("/api/alerts/reports").json()["tell"] is False
    assert client.put("/api/alerts/reports", json=ALL | {"figures": None}).status_code == 204
    saved = client.get("/api/alerts/reports").json()
    assert (saved["tell"], saved["figures"], saved["debt"], saved["symbols"]) == (True, None, 25, ["KO"])
    assert client.get("/api/alerts/reports/try/KO").json()["reports"][0]["text"] is None
    client.put("/api/alerts/reports", json=ALL)
    assert client.get("/api/alerts/reports/try/KO").json()["reports"][0]["text"] == "One figure in its text moved."
    assert client.put("/api/alerts/reports", json=ALL | {"debt": 0}).status_code == 422
    assert notices.view()["items"] == []
