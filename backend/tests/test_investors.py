import json
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import feeds, funds, investors, main, market, portfolio

DAYS = ("2026-06-30", "2026-09-30")


def report(*lines: tuple) -> pd.DataFrame:
    """Lines of (code, name, value, shares), and a kind when it is not ordinary shares."""
    rows = []
    for code, name, value, shares, *kind in lines:
        kind = kind[0] if kind else ""
        rows.append(
            {
                "Cusip": code,
                "Issuer": name,
                "Value": value,
                "SharesPrnAmount": shares,
                "PutCall": kind if kind in ("Put", "Call") else "",
                "Type": "Principal" if kind == "Bond" else "Shares",
            }
        )
    return pd.DataFrame(rows)


def compared(now: pd.DataFrame, before: pd.DataFrame | None, tickers: dict | None = None) -> dict:
    now, before = investors.shares_only(now), None if before is None else investors.shares_only(before)
    return investors.compare(now, before, DAYS, tickers or {}, {"KO": "Coca-Cola Company"})


def test_lines_for_each_manager_are_added_and_options_and_bonds_left_out():
    lines = investors.shares_only(
        report(
            ("A", "ALPHA", 100, 10),
            ("A", "ALPHA", 200, 20),
            ("A", "ALPHA", 900, 90, "Call"),
            ("B", "BETA", 5, 5, "Bond"),
        )
    )
    assert lines["shares"].to_dict() == {"A": 30}
    assert lines["value"].to_dict() == {"A": 300}


def test_one_correction_replaces_a_report_and_another_adds_to_it():
    first, second = report(("A", "ALPHA", 100, 10)), report(("B", "BETA", 50, 5))
    assert set(investors.as_corrected([(None, first), ("RESTATEMENT", second)]).index) == {"B"}
    assert set(investors.as_corrected([(None, first), ("NEW HOLDINGS", second)]).index) == {"A", "B"}


def test_what_changed_since_the_last_report():
    now = report(("K", "COCA COLA CO", 600, 60), ("M", "MORE", 300, 30), ("N", "NEW ONE", 100, 10))
    before = report(("K", "COCA COLA CO", 600, 60), ("M", "MORE", 200, 20), ("G", "GONE INC", 70, 7))
    out = compared(now, before, {"K": "KO"})
    assert [(r["symbol"], r["name"], r["part"], r["new"], r["change"]) for r in out["rows"]] == [
        ("KO", "Coca-Cola Company", 60, False, 0),
        (None, "More", 30, False, 50),
        (None, "New One", 10, True, None),
    ]
    assert ([g["name"] for g in out["gone"]], out["gone_count"]) == (["Gone Inc"], 1)


def test_a_split_is_not_a_purchase(monkeypatch):
    splits = pd.Series([2.0], index=pd.DatetimeIndex(["2026-08-15"]))
    monkeypatch.setattr(portfolio, "_history", lambda *_: {"splits": splits})
    now, before = report(("A", "ALPHA", 1100, 22)), report(("A", "ALPHA", 1000, 10))
    assert compared(now, before, {"A": "AAA"})["rows"][0]["change"] == 10
    # Without a ticker the splits cannot be looked up, so nothing is claimed.
    assert compared(now, before)["rows"][0]["change"] is None


def test_a_price_that_halved_without_a_split_changes_nothing(monkeypatch):
    none = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    monkeypatch.setattr(portfolio, "_history", lambda *_: {"splits": none})
    now, before = report(("A", "ALPHA", 500, 10)), report(("A", "ALPHA", 1000, 10))
    assert compared(now, before, {"A": "AAA"})["rows"][0]["change"] == 0


def test_a_company_with_a_new_code_is_not_sold_and_bought():
    out = compared(report(("A2", "ALPHA INC", 100, 10)), report(("A1", "ALPHA INC", 100, 10)))
    assert (out["rows"][0]["new"], out["rows"][0]["change"], out["gone_count"]) == (False, 0, 0)
    # Two kinds of share in one company stay apart.
    both = report(("C", "ALPHABET INC", 100, 10), ("D", "ALPHABET INC", 90, 9))
    out = compared(both, report(("C", "ALPHABET INC", 100, 10)))
    assert [r["new"] for r in out["rows"]] == [False, True]


def test_the_first_report_has_nothing_to_compare_with():
    out = compared(report(("A", "ALPHA", 100, 10)), None)
    assert "new" not in out["rows"][0] and out["gone"] == []


@pytest.fixture
def filed(monkeypatch):
    """A report already loaded, and a user who owns two stocks."""
    parts = (("KO", 90.0), ("PEP", 10.0))
    rows = [{"symbol": s, "name": s, "part": p, "value": 1.0, "new": False, "change": 0.0} for s, p in parts]
    data = {"rows": rows, "gone": [], "gone_count": 0, "date": "2026-09-30", "before": "2026-06-30"}
    data |= {"filed": "2026-11-16", "url": "u", "value": 1.0}
    calls = []
    monkeypatch.setattr(investors, "sec_identity", lambda: "a@b.c")
    monkeypatch.setattr(investors, "_fetch", lambda cik: calls.append(cik) or data)
    monkeypatch.setattr(portfolio, "held", lambda: ["PEP", "MSFT"])
    investors._report.clear()
    yield calls
    investors._report.clear()


def test_your_own_stocks_are_marked_and_never_saved_with_the_report(filed):
    got = investors.investor("berkshire")
    assert (got["name"], got["known_for"], got["count"]) == ("Berkshire Hathaway", "Warren Buffett", 2)
    assert got["yours"] == [{"symbol": "PEP", "name": "PEP", "part": 10}]
    assert "yours" not in json.loads((feeds.SAVED / "investor_berkshire.json").read_text())


def test_a_report_is_kept_for_a_day(filed):
    for _ in range(2):
        investors._report.clear()
        investors.investor("berkshire")
    assert filed == [1067983]


def test_an_investor_who_stopped_reporting_is_marked(filed, monkeypatch):
    class Later(date):
        @classmethod
        def today(cls):
            return cls(2027, 4, 1)

    assert not investors.investor("ark")["late"] or date.today() > date(2027, 2, 27)
    monkeypatch.setattr(investors, "date", Later)
    assert investors.investor("ark")["late"]


def test_the_pages_say_why_there_is_nothing(filed, monkeypatch):
    client = TestClient(main.app)
    assert len(client.get("/api/investors").json()) == 10
    assert client.get("/api/investors/nobody").status_code == 404
    monkeypatch.setattr(investors, "sec_identity", lambda: None)
    assert "SEC contact" in client.get("/api/investors/ark").json()["detail"]


# --- Holders of one company ---


def table(*lines: tuple) -> pd.DataFrame:
    day = pd.Timestamp("2026-09-30")
    return pd.DataFrame([{"Holder": h, "pctHeld": p, "pctChange": c, "Date Reported": day} for h, p, c in lines])


def test_the_five_largest_holders_under_names_people_know():
    lines = [("FMR, LLC", 0.02, 0.137), ("Blackrock Inc.", 0.08, -0.005), *((f"H{i}", 0.01, 0.0) for i in range(6))]
    out = investors.read_holders(table(*lines))
    assert len(out["holders"]) == 5 and out["date"] == "2026-09-30"
    assert [(h["name"], h["part"], h["change"]) for h in out["holders"][:2]] == [
        ("BlackRock", 8, -0.5),
        ("Fidelity (FMR)", 2, 13.7),
    ]


def test_everyone_doubling_at_once_is_a_split():
    out = investors.read_holders(table(("A", 0.08, 1.01), ("B", 0.05, 0.98), ("C", 0.04, 1.2)))
    assert [h["change"] for h in out["holders"]] == [None] * 3


def test_a_company_without_holders():
    assert investors.read_holders(pd.DataFrame()) == {"holders": [], "date": None}
    assert investors.read_holders(None)["holders"] == []


def test_share_classes_are_written_as_everywhere_else(monkeypatch):
    listed = pd.DataFrame({"symbol": ["BRK-B", "ABTA", "KO"]})
    monkeypatch.setattr(market, "tickers", lambda: listed)
    assert [market.with_dash(s) for s in ("BRKB", "BRK.B", "ABTA", "KO", "")] == ["BRK-B", "BRK-B", "ABTA", "KO", ""]
    monkeypatch.setattr(funds, "_codes", lambda: ({}, {"BRKB": "084670702"}))
    inside = {"date": None, "bonds": 0.0, "url": None, "full": True}
    inside["rows"] = [{"name": "Berkshire B", "cusip": "084670702", "symbol": "BRK-B", "weight": 100.0}]
    held = [{"symbol": "BRK-B", "name": "Berkshire Hathaway Inc.", "weight": 50.0}]
    held.append({"symbol": "FUND", "name": "A fund", "weight": 50.0})
    out = funds.look_through(held, lambda s: s == "FUND", lambda _: inside)
    assert [(c["symbol"], c["weight"]) for c in out["companies"]] == [("BRK-B", 100)]
