"""Spin-offs that MMI finds in the SEC's files by itself."""

import time
from datetime import date, timedelta

import pytest

from app import config, origins, portfolio, practice, spinoffs, spun
from tests.test_portfolio import bars, trade, world  # noqa: F401

DAY = date(2025, 6, 10)
OLD = origins._naming("OLDC", ["old company", "united machines"])


@pytest.mark.parametrize(
    ("said", "each"),
    [
        ("you will receive one share of NewCo common stock for every three shares of Old Company common stock", 1 / 3),
        ("one (1) share of our common stock for every four (4) shares of OLDC common stock you hold", 1 / 4),
        ("holders receive one-tenth of a share of NewCo common stock for every Old share held on that date", 0.1),
        ("will receive two shares of NewCo common stock for every five shares of OLDC common stock", 0.4),
        ("0.241917 shares of NewCo common stock for each share of Old Company common stock", 0.241917),
        ("entitled to receive one NEW SMITH common share for every two Old common shares held by such holder", 0.5),
        (
            "For every share of common stock of UMC held then, you will receive one-half share of NewCo",
            0.5,
        ),
        ("one share of NewCo common stock for each share of OLDC common stock", 1),
    ],
)
def test_reads_how_many_shares_come_for_one(said, each):
    assert origins.stated(f"What will I get? {said}. More.", OLD) == [pytest.approx(each, abs=1e-6)]


@pytest.mark.parametrize(
    "said",
    [
        "you will receive one share of NewCo common stock for every shares of Old Company common stock",  # left blank
        "one share of NewCo common stock for every three shares of Another Company common stock",
        "each employee gets 119.75 options for every award",
    ],
)
def test_says_nothing_where_the_form_does_not(said):
    assert origins.stated(said, OLD) == []


def test_names_without_their_legal_words():
    named = {
        "MERCK & CO., INC.": "MERCK",
        "DANAHER CORP /DE/": "DANAHER",
        "Vornado Realty Trust": "Vornado Realty",
        "3M CO": "3M",
    }
    assert {n: origins.core(n) for n in named} == named


def test_the_worth_decides_and_two_on_one_day_count_together():
    assert origins.agree({"NEW": (40.0, [0.5, 0.25])}, 10.4) == {"NEW": 0.25}
    assert origins.agree({"NEW": (40.0, [1.0])}, 10.0) == {}
    assert origins.agree({"ONE": (16.9, [1.0]), "TWO": (47.3, [0.5])}, 31.9) == {"ONE": 1.0, "TWO": 0.5}
    assert origins.agree({}, 10.0) == {}


def hit(cik, name, kind, day, number):
    return {"_id": f"{number}:{kind}.htm", "_source": {"ciks": [f"{cik:010d}"], "display_names": [name]}
            | {"file_type": kind, "file_date": day, "adsh": number}}  # fmt: skip


def test_reads_the_statement_for_shareholders_first_and_leaves_out_the_old_company():
    found = origins.registered(
        [
            hit(7, "NewCo Inc  (NEW, NEW-PA)  (CIK 0000000007)", "10-12B/A", "2025-05-02", "b"),
            hit(7, "NewCo Inc  (NEW, NEW-PA)  (CIK 0000000007)", "EX-99.1", "2025-03-01", "a"),
            hit(7, "NewCo Inc  (NEW, NEW-PA)  (CIK 0000000007)", "EX-99.1", "2025-05-02", "b"),
            hit(1, "Old Company  (OLDC)  (CIK 0000000001)", "10-12B", "2025-05-02", "c"),
        ],
        1,
    )
    assert found == {7: {"symbol": "NEW", "files": [("b", "EX-99.1.htm"), ("a", "EX-99.1.htm"), ("b", "10-12B/A.htm")]}}


def test_find_goes_from_the_ticker_to_the_form_and_to_the_number(monkeypatch):
    monkeypatch.setattr(origins, "_names", lambda s: (1, ["old company"]))
    monkeypatch.setattr(origins, "sec_identity", lambda: "Test test@example.com")
    asked = []

    def ask(words, day, **more):
        asked.append((words, more.get("forms")))
        return [hit(7, "NewCo  (NEW)  (CIK 0000000007)", "EX-99.1", "2025-05-02", "final" if more else "draft")]

    said = {
        "draft": "one share of NewCo for every shares of",
        "final": "one share of NewCo for every four shares of",
    }
    monkeypatch.setattr(origins, "_ask", ask)
    monkeypatch.setattr(origins, "_ticker", lambda cik: "NEWER")
    monkeypatch.setattr(origins, "start_of", lambda url, most: f"{said[url.split('/')[-2]]} Old Company common stock.")
    assert origins.find("OLDC", DAY, 25.0, lambda s, d: 100.0) == {"NEW": 0.25}
    assert asked == [("OLDC", None), ("OLDC", "8-K")]  # the form itself had the number left blank
    assert origins.find("OLDC", DAY, 25.0, lambda s, d: None) == {}  # nothing began to trade then
    # The search still shows a ticker that the new company has left behind.
    assert origins.find("OLDC", DAY, 25.0, lambda s, d: 100.0 if s == "NEWER" else None) == {"NEWER": 0.25}


# --- In the portfolio -----------------------------------------------------------------------------


@pytest.fixture
def unknown(world, monkeypatch):  # noqa: F811
    """AAA at $125 split off a fifth of its value. MMI's own list does not have it."""
    world["AAA"] = bars(100.0, splits={str(DAY): 1.25})
    world["NEW"] = bars(100.0)[str(DAY) :]
    monkeypatch.setattr(config, "sec_identity", lambda: "Test test@example.com")
    asked = []

    def find(symbol, day, lost, first_price):
        asked.append((symbol, day, lost, first_price("NEW", day), first_price("BBB", day)))
        return {"NEW": 0.25}

    monkeypatch.setattr(origins, "find", find)
    return asked


def test_an_unknown_spin_off_is_found_once_and_no_longer_counts_as_a_split(unknown):
    portfolio.add([trade(price=125)])
    assert spun.divide("AAA", portfolio.market.daily("AAA", 5, False)["Stock Splits"])[1].empty  # 5 for 4, as it looks
    (one,) = spinoffs.waiting()
    assert (one["symbol"], one["shares"]) == ("NEW", 2.5) and one["worth"] == pytest.approx(250)
    assert portfolio.view()["holdings"][0]["shares"] == 10
    spinoffs.waiting()
    # What a share lost, and a price only for something that began to trade then.
    assert unknown == [("AAA", DAY, pytest.approx(25), 100, None)]


def test_practice_is_looked_at_too_and_a_real_split_stays_one(unknown, monkeypatch):
    monkeypatch.setattr(origins, "find", lambda *a: unknown.append(a[0]) or {})
    monkeypatch.setattr(practice, "trades", lambda *_: [trade()])
    spinoffs.learn_all()
    spinoffs.learn_all()
    assert unknown == ["AAA"]
    assert list(portfolio._history("AAA", DAY)["splits"]) == [1.25]


def test_an_outage_is_not_kept_as_an_answer(unknown, monkeypatch):
    def down(*_):
        raise OSError("no answer")

    monkeypatch.setattr(origins, "find", down)
    portfolio.add([trade(price=125)])
    assert spinoffs.waiting() == [] and not spun.is_answered("AAA", DAY)


def test_a_new_one_is_looked_for_again_and_an_old_one_not():
    today = date.today()
    spun.keep("AAA", today, {})
    spun.keep("AAA", today - timedelta(days=90), {})
    assert spun.is_answered("AAA", today) and spun.is_answered("AAA", today - timedelta(days=90))
    later = time.time() + 2 * 86400
    with pytest.MonkeyPatch.context() as m:
        m.setattr(spun.time, "time", lambda: later)
        assert not spun.is_answered("AAA", today) and spun.is_answered("AAA", today - timedelta(days=90))
    spun.FOUND.write_text("half a fi")
    assert spun.parts("AAA", today) == {}
