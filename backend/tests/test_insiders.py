from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import alerts, insiders, main, market


def form(trades: str, owners: str = "", planned: str = "0", footnotes: str = "") -> str:
    owners = owners or owner("COOK TIMOTHY D", director=1)
    return f"""<?xml version="1.0"?><ownershipDocument><issuer><issuerCik>0000320187</issuerCik></issuer>{owners}
    <aff10b5One>{planned}</aff10b5One><nonDerivativeTable>{trades}</nonDerivativeTable>
    <footnotes>{footnotes}</footnotes></ownershipDocument>"""


def owner(name: str, director=0, officer=0, title="", cik="0001") -> str:
    return f"""<reportingOwner><reportingOwnerId><rptOwnerCik>{cik}</rptOwnerCik><rptOwnerName>{name}</rptOwnerName>
    </reportingOwnerId><reportingOwnerRelationship><isDirector>{director}</isDirector><isOfficer>{officer}</isOfficer>
    <officerTitle>{title}</officerTitle></reportingOwnerRelationship></reportingOwner>"""


def row(code="P", shares="100", price="50", day="2026-06-01", title="Common Stock", note="") -> str:
    note = f'<footnoteId id="{note}"/>' if note else ""
    return f"""<nonDerivativeTransaction><securityTitle><value>{title}</value></securityTitle>
    <transactionDate><value>{day}</value></transactionDate>
    <transactionCoding><transactionCode>{code}</transactionCode>{note}</transactionCoding>
    <transactionAmounts><transactionShares><value>{shares}</value></transactionShares>
    <transactionPricePerShare><value>{price}</value></transactionPricePerShare></transactionAmounts>
    </nonDerivativeTransaction>"""


def trade(**changes) -> dict:
    base = {"code": "P", "day": "2026-06-01", "shares": 100.0, "price": 50.0, "after": 900.0, "for_tax": False}
    return base | changes


def filing(id: str, trades: list[dict], cik="1", filed="2026-06-02", amends=False, planned=False) -> dict:
    who = {"cik": cik, "name": f"Person {cik}", "role": "Director"}
    return {"id": id, "owner": who, "trades": trades, "filed": filed, "amends": amends, "planned": planned, "url": id}


def total(*filings, history=None) -> dict:
    return insiders.collect(list(filings), history, "2026-01-01")


@pytest.mark.parametrize(
    ("listed", "shown"),
    [
        ("COOK TIMOTHY D", "Timothy D Cook"),
        ("Tan Lip Bu", "Lip Bu Tan"),
        ("ROGERS JOHN W JR", "John W Rogers Jr"),
        ("SMITH JOHN A III", "John A Smith III"),
        ("DE LA CRUZ ANA M", "Ana M De La Cruz"),
        ("MCDONALD MARY", "Mary McDonald"),
        ("McKinstry Nancy", "Nancy McKinstry"),
        ("Berkshire Hathaway Inc", "Berkshire Hathaway Inc"),
        ("CHER", "Cher"),
    ],
)
def test_names_read_the_usual_way_round(listed, shown):
    assert insiders.person(listed) == shown


def test_a_form_is_read_and_other_securities_are_left_out():
    owners = owner("Big Fund LP", director=1, cik="0009") + owner(
        "COOK TIMOTHY D", officer=1, title="PRESIDENT &amp; CEO"
    )
    got = insiders.parse(form(row() + row(title="Series A Preferred Stock") + row(price=""), owners, planned="true"))
    assert got["owner"] == {"cik": "1", "name": "Timothy D Cook", "role": "President & CEO"}
    assert (got["company"], got["planned"]) == (320187, True)
    assert [(t["code"], t["shares"], t["price"]) for t in got["trades"]] == [("P", 100, 50), ("P", 100, None)]


def test_a_large_holder_who_is_not_an_executive_or_director_is_not_an_insider_here():
    assert insiders.parse(form(row(), owner("Big Fund LP")))["owner"] is None


def test_sales_that_only_cover_tax_are_recognised():
    note = '<footnote id="F1">Shares sold to cover the tax due when the award vested.</footnote>'
    got = insiders.parse(form(row("S", note="F1") + row("S"), footnotes=note))
    assert [t["for_tax"] for t in got["trades"]] == [True, False]


def test_only_purchases_are_listed_and_only_unplanned_sales_are_totalled():
    kinds = [trade(code=c, after=i) for i, c in enumerate("AFGMSP")]
    planned = filing("b", [trade(code="S", after=50)], cik="2", planned=True)
    out = total(filing("a", [*kinds, trade(code="S", for_tax=True, after=60)]), planned)
    assert (len(out["buys"]), out["bought"], out["sellers"], out["sold"]) == (1, 5000, 1, 5000)


def test_a_correction_replaces_the_trade_it_corrects():
    # Nike's chief executive did this in April 2026: 42.265 a share became 42.27.
    wrong, other = trade(price=42.265), trade(day="2026-05-20", shares=7.0, price=40.0)
    out = total(filing("a", [wrong, other]), filing("b", [trade(price=42.27)], filed="2026-06-09", amends=True))
    assert out["bought"] == pytest.approx(100 * 42.27 + 280)
    # A purchase corrected to be something else is no longer a purchase.
    assert total(filing("a", [trade()]), filing("b", [trade(code="J")], amends=True))["buys"] == []


def test_one_trade_reported_by_two_people_counts_once():
    assert total(filing("a", [trade()]), filing("b", [trade()], cik="2"))["bought"] == 5000
    # Two directors who each bought 100 shares at the same price hold different amounts afterwards.
    assert total(filing("a", [trade()]), filing("b", [trade(after=100.0)], cik="2"))["buyers"] == 2
    # Two equal lots within one filing are two trades.
    assert total(filing("a", [trade(), trade()]))["bought"] == 10000


def history(low: float, high: float, splits: dict | None = None) -> dict:
    index = pd.DatetimeIndex(["2026-05-29", "2026-06-01"])
    splits = pd.Series(list((splits or {}).values()), dtype=float, index=pd.DatetimeIndex(list(splits or {})))
    return {"low": pd.Series(low, index=index), "high": pd.Series(high, index=index), "splits": splits}


def test_a_price_far_from_the_market_is_left_out_and_counted():
    typo = filing("a", [trade(price=5000.0)])
    out = total(typo, filing("b", [trade(price=None)], cik="2"), history=history(48, 52))
    assert (out["buys"], out["left_out"]) == ([], 2)


def test_a_purchase_before_a_split_is_shown_in_todays_shares():
    [buy] = total(filing("a", [trade()]), history=history(4.8, 5.2, {"2026-06-15": 10}))["buys"]
    assert (buy["shares"], buy["price"], buy["value"]) == (1000, 5, 5000)


def buy(id: str, who: str, filed: str, value: float, planned=False, corrected=False) -> dict:
    return {"id": id, "person": who, "filed": filed, "value": value, "planned": planned, "corrected": corrected}


def test_an_alert_needs_a_large_purchase_or_several_people():
    small = [buy("a", "1", "2026-06-01", 20_000), buy("b", "2", "2026-06-03", 20_000)]
    assert insiders.worth_an_alert(small, "2026-06-01") == []
    more = [*small, buy("c", "3", "2026-06-05", 20_000), buy("d", "4", "2026-06-06", 20_000)]
    assert [(b["id"], b["together"]) for b in insiders.worth_an_alert(more, "2026-06-01")] == [("c", 3)]
    # The same person three times, tiny purchases, and people months apart are not several insiders.
    assert insiders.worth_an_alert([buy(i, "1", "2026-06-01", 20_000) for i in "abc"], "2026-06-01") == []
    assert insiders.worth_an_alert([buy(i, i, "2026-06-01", 500) for i in "abc"], "2026-06-01") == []
    apart = [buy(str(m), str(m), f"2026-0{m}-01", 20_000) for m in (2, 4, 6)]
    assert insiders.worth_an_alert(apart, "2026-01-01") == []
    big = [buy("a", "1", "2026-06-01", 100_000), buy("b", "2", "2026-06-01", 900_000, planned=True)]
    assert [b["id"] for b in insiders.worth_an_alert(big, "2026-06-01")] == ["a"]
    assert insiders.worth_an_alert(big, "2026-06-02") == []
    assert insiders.worth_an_alert([buy("a", "1", "2026-06-01", 900_000, corrected=True)], "2026-06-01") == []


def test_the_alert_names_who_bought_and_a_failed_source_does_not_stop_the_others(monkeypatch):
    found = {**buy("x", "1", "2026-06-02", 2_948_500), "name": "Tim Cook", "role": "Director", "together": 3}
    found |= {"days": ["2026-06-01"], "price": 58.97, "url": "https://www.sec.gov/x"}

    def look(symbol, since):
        if symbol == "BAD":
            raise market.DataUnavailable("no")
        return [found]

    monkeypatch.setattr(insiders, "alerts_for", look)
    [alert] = alerts._insider_buys({"BAD", "NKE"}, "2026-06-01")
    assert alert["id"] == "insider x"
    assert alert["text"].splitlines() == [
        "NKE: Tim Cook (Director) bought $2.9 million of its shares on Jun 1, at about $58.97 each.",
        "3 insiders have reported buying within 30 days.",
        "https://www.sec.gov/x",
    ]


def test_a_source_that_fails_is_not_shown_as_no_purchases(monkeypatch, tmp_path):
    def broken(*_):
        raise OSError("offline")

    monkeypatch.setattr(insiders.feeds, "DB", tmp_path / "feeds.db")
    monkeypatch.setattr(insiders, "sec_identity", lambda: "Name name@site.org")
    monkeypatch.setattr(insiders, "_download", broken)
    with pytest.raises(market.DataUnavailable):
        insiders.insiders("FAIL1")


def test_sales_without_a_plan_are_listed_like_purchases():
    first = filing(
        "a", [trade(code="S", shares=10.0, after=5.0), trade(code="S", day="2026-06-03", shares=30.0, price=60.0)]
    )
    both = filing("b", [trade(), trade(code="S", after=1.0)], cik="2", filed="2026-06-09")
    planned = filing("c", [trade(code="S", after=2.0)], cik="3", planned=True)
    out = total(first, both, planned)
    assert [(s["id"], s["shares"], s["value"]) for s in out["sales"]] == [("a", 40, 2300), ("b", 100, 5000)]
    assert (out["sellers"], out["sold"]) == (2, 7300) and [b["id"] for b in out["buys"]] == ["b"]


def test_looking_back_further_asks_for_the_older_filings_too(monkeypatch):
    import edgar

    asked = []

    class Company:
        cik = 1

        def __init__(self, symbol):
            pass

        def get_filings(self, form, trigger_full_load):
            asked.append(trigger_full_load)
            return []

    monkeypatch.setattr(edgar, "Company", Company)
    monkeypatch.setattr(insiders, "sec_identity", lambda: "Test test@example.org")
    insiders.insiders.clear()
    client = TestClient(main.app)
    year, longer = (client.get(f"/api/company/ZZZ/insiders{q}").json() for q in ("", "?longer=true"))
    apart = date.fromisoformat(year["since"]) - date.fromisoformat(longer["since"])
    assert asked == [False, True] and apart.days == 2 * 365
    insiders.insiders.clear()


def test_one_filing_that_does_not_come_does_not_hide_the_others(monkeypatch):
    tried = []

    def read(f):
        tried.append(f.accession_no)
        if f.accession_no == "late" and tried.count("late") < 3 or f.accession_no.startswith("never"):
            raise OSError("The SEC sent a web page")
        return {"id": f.accession_no}

    def names(*ids):
        return [SimpleNamespace(accession_no=i) for i in ids]

    monkeypatch.setattr(insiders, "WAITS", (0, 0))
    monkeypatch.setattr(insiders, "_parsed", read)
    assert insiders._read_all(names("a", "late", "b")) == [{"id": "a"}, {"id": "late"}, {"id": "b"}]
    assert insiders._read_all(names("a", "never", "b")) == [{"id": "a"}, None, {"id": "b"}]
    assert insiders._read_all([]) == []
    for gone in (["never"], ["a", *(f"never{i}" for i in range(9))]):  # then "no purchases" would not be true
        with pytest.raises(OSError):
            insiders._read_all(names(*gone))
