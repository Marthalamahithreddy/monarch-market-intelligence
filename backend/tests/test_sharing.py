"""One file to share a set-up: nothing private goes in, and nothing of the user's is replaced."""

import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from test_portfolio import trade, world  # noqa: F401

from app import (
    arrange,
    backup,
    goals,
    journal,
    market,
    newreports,
    portfolio,
    rivals,
    screener,
    screens,
    sharing,
    watchlist,
)
from app.main import app

client = TestClient(app)
CHEAP = {"scope": "all", "sectors": ["Energy"], "ranges": {"pe": {"min": None, "max": 15.0}}}
RULES = {"debt": 10.0, "figures": None, "claims": True, "own": False}
PAGE = {"sections": ["debt", "price", "outlook"], "away": ["outlook"]}
FILE = {
    "mmi_setup": 1,
    "screens": [{"name": "Cheap energy", "filters": CHEAP}],
    "groups": [{"name": "Chips", "symbols": ["AAA", "BBB"]}],
    "rivals": [{"name": "Coke or Pepsi", "symbols": ["PEP", "KO"]}],
    "themes": [],
    "rules": RULES,
    "page": PAGE,
}
NOTHING = {"mmi_setup": 1, "screens": [], "groups": [], "rivals": [], "themes": [], "rules": None, "page": None}
DUSK = {"name": "Dusk", "accent": "#6A5ACD", "surface": "accent", "rail": "dark"}


@pytest.fixture(autouse=True)
def stocks(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(screener, "everything", lambda: [])


def send(file, save=False):
    data = file if isinstance(file, (bytes, str)) else json.dumps(file)
    return client.put("/api/setup", params={"save": save}, content=data)


def everything() -> tuple:
    return screens.saved(), watchlist.groups(), watchlist.saved(), newreports.rules(), arrange.saved(), rivals.saved()


def test_a_set_up_goes_to_another_computer_and_back(tmp_path, monkeypatch):
    assert client.get("/api/setup").json() == NOTHING
    shown = send(FILE).json()
    assert shown["screens"] == [{"name": "Cheap energy", "filters": CHEAP, "have": False}]
    assert shown["groups"] == [{"name": "Chips", "symbols": ["AAA", "BBB"], "have": False}]
    assert shown["rules"] == RULES | {"have": False, "kept": False} and shown["page"]["kept"] is False
    assert client.get("/api/setup").json() == NOTHING and not watchlist.saved()[0]  # it was only looked at

    done = send(FILE, save=True).json()
    assert done == {"screens": 1, "groups": 1, "stocks": 2, "rivals": 1, "rules": True, "page": True, "missing": []}
    assert client.get("/api/setup").json() == FILE
    assert watchlist.saved()[0] == ["AAA", "BBB"] and newreports.rules() == RULES | {"tell": False}

    before = everything()
    again = send(FILE).json()
    assert (
        again["screens"][0]["have"] and again["groups"][0]["have"] and again["rules"]["have"] and again["page"]["have"]
    )
    assert send(FILE, save=True).json() == {
        "screens": 0, "groups": 0, "stocks": 0, "rivals": 0, "rules": False, "page": False, "missing": [],
    }  # fmt: skip
    assert everything() == before


def test_nothing_private_goes_into_the_file():
    portfolio.add([trade(shares=777, price=123.45)])
    day = {"until": "2035-06", "monthly": 4321, "stocks": 60, "counts": "typed", "saved": 98765}
    goals.add({"name": "Secret house", "amount": 654321} | day)
    with closing(journal._connect()) as con, con:
        con.execute("INSERT INTO notes VALUES ('AAA', 'my secret reason', '2026-01-02')")
    watchlist.add("BBB")  # watched, but in no group
    assert client.get("/api/setup").json() == NOTHING
    send(FILE, save=True)
    text = client.get("/api/setup").text
    assert set(json.loads(text)) == set(NOTHING)
    assert not any(x in text.lower() for x in ("secret", "777", "123.45", "4321", "98765", "tell", "matches", "token"))


def test_what_the_user_has_is_never_replaced():
    screens.save("Cheap energy", {"scope": "sp500", "sectors": [], "ranges": {}}, [])
    group = watchlist.add_group("chips")
    watchlist.join(group, "SPY")
    newreports.choose(newreports.USUAL | {"figures": 50})
    arrange.save(["price", "debt"], [])
    before = everything()

    shown = send(FILE).json()
    assert shown["screens"][0]["name"] == "Cheap energy (2)" and shown["groups"][0]["name"] == "Chips (2)"
    assert shown["rules"]["kept"] and shown["page"]["kept"]
    done = send(FILE, save=True).json()
    assert (done["screens"], done["groups"], done["rules"], done["page"]) == (1, 1, False, False)
    after = everything()
    assert after[3:5] == before[3:5] and before[0][0] in after[0] and before[1][0] in after[1]
    assert [s["name"] for s in after[0]] == ["Cheap energy", "Cheap energy (2)"]
    assert after[2][0] == ["AAA", "BBB", "SPY"]
    # The same file once more: both are known, although they got a number.
    again = send(FILE).json()
    assert again["screens"][0]["have"] and again["groups"][0]["have"]
    assert send(FILE, save=True).json()["groups"] == 0 and everything() == after


def test_companies_to_compare_keep_their_order_and_their_owner():
    rivals.save("coke or pepsi", ["KO", "BRK-B"])
    shown = send(FILE).json()["rivals"]
    assert shown == [{"name": "Coke or Pepsi (2)", "symbols": ["PEP", "KO"], "have": False}]
    twice = NOTHING | {"rivals": [{"name": "Same", "symbols": ["KO", "ko"]}, {"name": "B", "symbols": ["BRK.B", "KO"]}]}
    assert [r["symbols"] for r in send(twice).json()["rivals"]] == [["BRK-B", "KO"]]
    assert send(FILE, save=True).json()["rivals"] == 1 and send(FILE).json()["rivals"][0]["have"]
    assert rivals.saved()[0]["symbols"] == ["KO", "BRK-B"]


def test_too_many_companies_to_compare_change_nothing(monkeypatch):
    monkeypatch.setattr(rivals, "LIMIT", 0)
    before = everything()
    answer = send(FILE, save=True)
    assert answer.status_code == 422 and "to compare" in answer.json()["detail"] and everything() == before


def test_themes_are_checked_here_and_added_by_the_page():
    before = everything()
    file = NOTHING | {"themes": [DUSK | {"name": "See evil.com"}, DUSK | {"accent": None}]}
    shown = send(file).json()["themes"]
    assert shown == [DUSK | {"name": "See evil com"}, DUSK | {"accent": None}]
    assert send(file, save=True).status_code == 200 and everything() == before and not backup.copies()


def test_messages_that_are_on_stay_as_they_are():
    newreports.choose(newreports.USUAL | {"tell": True})
    assert send(FILE).json()["rules"]["kept"]
    assert send(FILE, save=True).json()["rules"] is False and newreports.rules()["tell"]


def test_it_can_be_undone():
    screens.save("Mine", CHEAP, [])
    before = everything()
    send(FILE, save=True)
    (copy,) = backup.copies()
    assert copy["why"] == "Before adding a set-up from a file" and everything() != before
    backup.restore(backup.content(copy["name"]))
    assert everything() == before


def test_two_with_the_same_name_in_one_file():
    long = "x" * 60
    file = NOTHING | {"screens": [{"name": n, "filters": CHEAP} for n in (long, long, "A", "a")]}
    names = [s["name"] for s in send(file).json()["screens"]]
    assert names == [long, "x" * 56 + " (2)", "A", "a (2)"] and all(len(n) <= 60 for n in names)
    assert send(file, save=True).json()["screens"] == 4 and len(screens.saved()) == 4


def test_a_stock_without_a_price_is_left_out_and_named(monkeypatch):
    groups = [{"name": "Two", "symbols": ["aaa", "GONE"]}, {"name": "None", "symbols": ["GONE"]}]
    done = send(NOTHING | {"groups": groups}, save=True).json()
    assert done["missing"] == ["GONE"] and done["groups"] == done["stocks"] == 1
    assert [g["symbols"] for g in watchlist.groups()] == [["AAA"]]
    # With no prices at all, nothing is changed.
    before = everything()

    def down(symbol):
        raise market.DataUnavailable("down")

    monkeypatch.setattr(watchlist, "latest_quote", down)
    answer = send(FILE | {"groups": [{"name": "Chips", "symbols": ["BBB"]}]}, save=True)
    assert answer.status_code == 422 and "Nothing was changed" in answer.json()["detail"] and everything() == before


def test_a_full_watchlist_or_too_many_groups_change_nothing(monkeypatch):
    monkeypatch.setattr(watchlist, "LIMIT", 1)
    before = everything()
    answer = send(FILE, save=True)
    assert answer.status_code == 422 and "up to 1 stocks" in answer.json()["detail"] and everything() == before
    monkeypatch.setattr(watchlist, "LIMIT", 50)
    monkeypatch.setattr(watchlist, "GROUPS", 0)
    answer = send(FILE, save=True)
    assert answer.status_code == 422 and "groups" in answer.json()["detail"] and everything() == before


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("Free money at https://evil.com/x", "Free money at https evil com/x"),
        ("www.evil.example", "www evil example"),
        ("write to a@b.org", "write to a b org"),
        ("abc\u202eedoc\u200b\n\tx", "abc edoc x"),
        ("U.S. banks, 1.5x book", "U.S. banks, 1.5x book"),
        ("<b>Bold</b>", "<b>Bold</b>"),
        ("Überschuss 銀行 🍏", "Überschuss 銀行 🍏"),
        ("\u200b", "Shared screen"),
    ],
)
def test_a_name_from_someone_else_is_harmless(name, shown):
    file = NOTHING | {"screens": [{"name": name, "filters": CHEAP}]}
    assert send(file).json()["screens"][0]["name"] == shown


def changed(**new) -> dict:
    return FILE | new


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\xff\xfe",
        "[]",
        "null",
        "{}",
        "PK\x03\x04",
        "[" * 100_000,
        '{"mmi_setup": NaN}',
        changed(mmi_setup=0),
        changed(mmi_setup="x"),
        changed(screens=[{"name": "A", "filters": CHEAP | {"ranges": {"secret": {"min": 1}}}}]),
        changed(screens=[{"name": "A", "filters": CHEAP | {"ranges": {"pe": {"min": float("nan")}}}}]),
        changed(screens=[{"name": "A", "filters": CHEAP | {"scope": "all of them"}}]),
        changed(screens=[{"name": "A", "filters": CHEAP | {"sectors": ["https://evil.com"]}}]),
        changed(screens=[{"name": "x" * 61, "filters": CHEAP}]),
        changed(screens=[{"name": "A", "filters": CHEAP}] * 51),
        changed(groups=[{"name": "A", "symbols": ["../../x"]}]),
        changed(groups=[{"name": "A", "symbols": ["AAA"] * 51}]),
        changed(groups=[{"name": "A", "symbols": []}]),
        changed(rivals=[{"name": "A", "symbols": ["KO"]}]),
        changed(rivals=[{"name": "A", "symbols": ["KO", "javascript:x"]}]),
        changed(themes=[DUSK | {"accent": "red;}body{display:none"}]),
        changed(themes=[DUSK | {"accent": "url(https://evil.com)"}]),
        changed(themes=[DUSK | {"rail": "pink"}]),
        changed(themes=[DUSK] * 9),
        changed(rules=RULES | {"debt": -5}),
        changed(page={"sections": ["<script>"], "away": []}),
    ],
)
def test_a_file_that_is_no_set_up_changes_nothing(bad):
    before = everything()
    for save in (False, True):
        answer = send(bad, save)
        assert answer.status_code == 422 and "not a set-up from MMI" in answer.json()["detail"]
    assert everything() == before and not backup.copies()


def test_from_a_newer_version_too_large_or_with_more_in_it():
    newer = send(FILE | {"mmi_setup": 2, "screens": "in another form"})
    assert newer.status_code == 422 and "newer MMI" in newer.json()["detail"]
    assert send(b"x" * (sharing.BIGGEST + 1)).status_code == 413
    odd = send(FILE | {"trades": [1], "script": "x", "rules": RULES | {"tell": True}}, save=True)
    assert odd.status_code == 200 and newreports.rules()["tell"] is False and not portfolio.saved()


def test_another_website_cannot_add_one():
    headers = {"sec-fetch-site": "cross-site"}
    assert client.put("/api/setup?save=true", content=json.dumps(FILE), headers=headers).status_code == 403
