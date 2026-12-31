"""In which annual reports a phrase is. "Not there" may only be said of a report that was really searched."""

from types import SimpleNamespace

import pytest
from edgar import httprequests
from fastapi.testclient import TestClient

from app import boasts, market, phrases
from app.main import app

client = TestClient(app)


def number(year: int) -> str:
    return f"0000000001-{year % 100:02d}-000001"


def hit(year: int, kind: str = "10-K", form: str = "10-K", name: str = "") -> dict:
    name = name or ("annual.htm" if kind.startswith("10-K") else "ex13.htm")
    of = {"adsh": number(year), "form": form, "file_type": kind, "period_ending": f"{year}-12-31", "file_date": "x"}
    return {"_id": f"{number(year)}:{name}", "_source": of}


@pytest.fixture
def sec(monkeypatch):
    """The SEC's search with a cover page for each year from 2020 to 2024."""
    answers = {phrases.ON_EVERY_COVER: [hit(y) for y in range(2020, 2025)]}
    asked: list[str] = []

    def ask(phrase, cik, start, today):
        asked.append(phrase)
        found = answers.get(phrase, [])
        return {"total": {"value": len(found)}, "hits": found[start : start + phrases.PAGE]}

    for cached in (phrases._held, phrases._exhibits, phrases._look, phrases._sentence):
        cached.clear()
    monkeypatch.setattr(phrases, "_ask", ask)
    monkeypatch.setattr(phrases, "_company", lambda symbol: 1)
    ends = [{"period_end": f"{y}-12-31"} for y in range(2018, 2025)]
    monkeypatch.setattr(phrases, "financials", lambda symbol: {"annual": ends})
    return SimpleNamespace(answers=answers, asked=asked, ends=ends)


def marks(phrase: str) -> dict[str, bool | None]:
    return {r["period_end"][:4]: r["there"] for r in phrases.look("ACME", phrase)["reports"]}


def test_every_report_is_marked_the_newest_first(sec):
    sec.answers["the leader in"] = [hit(2022), hit(2023)]
    assert list(marks("the leader in").items()) == [
        ("2024", False),
        ("2023", True),
        ("2022", True),
        ("2021", False),
        ("2020", False),
    ]


def test_a_report_the_search_lacks_is_not_called_one_without_the_phrase(sec):
    del sec.answers[phrases.ON_EVERY_COVER][2]
    assert marks("the leader in")["2022"] is None


def test_reports_of_another_company_under_the_same_number_do_not_count(sec, monkeypatch):
    old = [hit(y) for y in range(2020, 2025)]
    for h in old:
        year = int(h["_source"]["period_ending"][:4])
        h["_source"]["file_date"] = f"{year + 1}-02-01"
    sec.answers[phrases.ON_EVERY_COVER] = sec.answers["the leader in"] = old
    monkeypatch.setattr(phrases, "financials", lambda _: {"annual": [], "own_since": "2024-02-01"})
    found = phrases.look("ACME", "the leader in")
    assert [r["period_end"][:4] for r in found["reports"]] == ["2024", "2023"]
    assert found["own_since"] == "2024-02-01"


def test_exhibit_13_counts_and_other_exhibits_and_corrections_do_not(sec):
    sec.answers["the leader in"] = [
        hit(2024, "EX-13.1"),
        hit(2023, "EX-99", name="more.htm"),
        hit(2022, "10-K/A", form="10-K/A"),
    ]
    found = marks("the leader in")
    assert (found["2024"], found["2023"], found["2022"]) == (True, False, False)


def test_only_ten_reports_are_shown(sec):
    sec.answers[phrases.ON_EVERY_COVER] = [hit(y) for y in range(2005, 2025)]
    assert len(marks("the leader in")) == 10


def test_a_phrase_with_more_answers_than_are_read_gives_no_false_no(sec):
    many = [hit(2024, "EX-21", name=f"e{i}.htm") for i in range(phrases.PAGE * phrases.PAGES + 1)]
    sec.answers["very common"] = [hit(2023), *many]
    found = marks("very common")
    assert found["2023"] is True and found["2021"] is None


def test_more_than_one_page_of_answers_is_read(sec):
    others = [hit(2024, "EX-21", name=f"e{i}.htm") for i in range(phrases.PAGE)]
    sec.answers["common"] = [*others, hit(2021)]
    found = marks("common")
    assert found["2021"] is True and found["2020"] is False


@pytest.mark.parametrize(
    ("typed", "used"),
    [
        ("  the  leader in ", "the leader in"),
        ("“the leader in”", "the leader in"),
        ("we believe the Company's leading position", "leading position"),
        ("the world’s most trusted brand of tools", "most trusted brand of tools"),
        ("U.S. exporter", "U.S. exporter"),
        ("24/7", "24/7"),
    ],
)
def test_what_is_searched(typed, used):
    assert phrases.TOKEN.findall(phrases.searched(typed)) == phrases.TOKEN.findall(used)


@pytest.mark.parametrize("typed", ["McDonald's", "the Company's risk", "ai", "$ %", '"*"'])
def test_what_cannot_be_searched_is_said(typed, sec):
    answer = client.get("/api/company/ACME/phrase", params={"q": typed})
    assert answer.status_code == 422 and not sec.asked


def test_a_left_out_word_and_ignored_signs_are_told(sec):
    assert phrases.look("ACME", "the leader in")["shorter"] is False
    assert phrases.look("ACME", "Acme's leading position")["shorter"] is True
    assert phrases.look("ACME", "Disney+ service")["signs"] is True


@pytest.fixture
def pages(sec, monkeypatch):
    read: dict[str, str] = {}

    def page(url):
        read.setdefault("asked", "")
        read["asked"] += url.rsplit("/", 1)[1] + " "
        return read.get(url.rsplit("/", 1)[1], "<p>Nothing to see.</p>")

    monkeypatch.setattr(phrases, "read_page", page)
    return read


def test_a_year_shows_the_sentence(sec, pages):
    sec.answers["the leader in"] = [hit(2023)]
    pages["annual.htm"] = (
        "<p>The Leader In Anvils</p><p>We sell. Acme is the&#160;leader in anvils, by weight. It is.</p>"
    )
    said = phrases.sentence("ACME", "the leader in", number(2023))
    assert said["pieces"] == ["Acme is ", "the leader in", " anvils, by weight."] and said["count"] == 2


def test_a_phrase_the_search_missed_is_found_in_the_report(sec, pages):
    pages["annual.htm"] = "<p>Our report expresse</span><span>d an unqualified opinion on the accounts of Acme.</p>"
    said = phrases.sentence("ACME", "expressed an unqualified opinion", number(2021))
    assert said["pieces"][1] == "expressed an unqualified opinion"


def test_a_year_without_it_is_read_with_its_exhibit_13(sec, pages):
    sec.answers[phrases.IN_EVERY_ACCOUNTS] = [hit(2021), hit(2021, "EX-13")]
    said = phrases.sentence("ACME", "the leader in", number(2021))
    assert said["pieces"] is None and pages["asked"].split() == ["annual.htm", "ex13.htm"]


def test_a_report_the_search_does_not_hold_is_not_opened(sec, pages):
    with pytest.raises(market.DataUnavailable):
        phrases.sentence("ACME", "the leader in", number(2010))
    assert not pages


def test_a_sign_counts_if_the_report_has_it():
    page = "<p>THE DISNEY COMPANY.</p><p>Disney has parks. Watch Disney+ at home on every screen you own.</p>"
    said = phrases.quoted(page, "Disney+")
    assert said == {"pieces": ["Watch ", "Disney+", " at home on every screen you own."], "count": 1}


def test_a_part_of_a_word_is_not_the_word():
    assert phrases.quoted("<p>We lead in anvils and we mislead in nothing at all.</p>", "ad in") is None


def test_a_long_sentence_is_cut_around_the_phrase():
    page = f"<p>{'before ' * 200}the leader in anvils {'after ' * 200}end.</p>"
    before, middle, after = phrases.quoted(page, "the leader in")["pieces"]
    assert middle == "the leader in" and before.startswith("… ") and after.endswith(" …")
    assert len(before + middle + after) < phrases.MOST + 20


def reply(status: int = 200, **found) -> SimpleNamespace:
    return SimpleNamespace(status_code=status, json=lambda: {"hits": {"total": {"value": 0}, "hits": []}, **found})


@pytest.mark.parametrize("bad", [{"timed_out": True}, {"_shards": {"failed": 1}}, {"status": 500}])
def test_a_failed_or_partial_answer_is_asked_again(monkeypatch, bad):
    answers = [reply(**bad), reply()]
    monkeypatch.setattr(phrases, "WAIT", 0)
    monkeypatch.setattr(httprequests, "get_once", lambda url: answers.pop(0))
    monkeypatch.setattr(httprequests, "inspect_response", inspect)
    assert phrases._ask("the leader in", 1, 0, phrases.dt.date(2026, 1, 1))["hits"] == [] and not answers


def inspect(answer):
    if answer.status_code != 200:
        raise RuntimeError(answer.status_code)


def test_without_an_answer_nothing_is_claimed(monkeypatch):
    monkeypatch.setattr(phrases, "WAIT", 0)
    monkeypatch.setattr(httprequests, "get_once", lambda url: reply(500))
    monkeypatch.setattr(httprequests, "inspect_response", inspect)
    with pytest.raises(market.DataUnavailable, match="did not answer"):
        phrases._ask("the leader in", 1, 0, phrases.dt.date(2026, 1, 1))


@pytest.mark.parametrize(
    ("claim", "words"),
    [
        ("Caterpillar is also a leading U.S. exporter.", "a leading U.S. exporter"),
        ("BetterHelp is the leader in the online market by number of members.", "the leader in the online market"),
        ("We are the largest, and we grow.", "the largest"),
        ("Acme is the world’s largest maker of anvils.", "largest maker of anvils"),
        ("Acme is a leading global seller with over 40,000 shops.", "a leading global seller"),
        ("We sell anvils.", None),
    ],
)
def test_the_words_of_a_claim_that_are_looked_for(claim, words):
    assert boasts.core(claim) == words
