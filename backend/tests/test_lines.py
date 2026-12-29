from datetime import date

import pytest

from app import lines

SINCE = date(2026, 5, 1)
WARNING = "New rules could raise our costs, and we may not be able to pass them on to our customers."


def passage(*sentences: str, title: str | None = None, new_title: bool = False, old: str = "") -> dict:
    pieces = [[old, False]] * bool(old) + [[" ".join(sentences), True]]
    return {"heading": title, "new_heading": new_title, "pieces": pieces, "words": 20}


def arranged(*passages: dict) -> list[dict]:
    section = {"name": "Risk factors", "added": list(passages)}
    lines.arrange([section], SINCE)
    return section["added"]


@pytest.mark.parametrize(
    ("news", "less"),
    [
        (
            "In June 2026, our Chief Financial Officer resigned, and the Board appointed an interim successor.",
            "The loss of our Chief Financial Officer could harm our business if we cannot find a successor.",
        ),
        (
            "We recorded an impairment of $310 million for our plant in Ohio during the second quarter of 2026.",
            "No impairment of goodwill was recorded in the second quarter of 2026 or in the one before it.",
        ),
        (
            "In June 2026, a jury reached a verdict against us and awarded the plaintiffs $42 million.",
            "In June 2019, a jury reached a verdict against us and awarded the plaintiffs $42 million.",
        ),
        (
            "In June 2026, we completed the acquisition of a maker of batteries for $2.4 billion in cash.",
            "In June 2026, we adopted a new accounting standards update that the FASB issued for income taxes.",
        ),
    ],
)
def test_what_happened_scores_more_than_warnings_old_news_and_routine(news, less):
    assert lines.score(news, SINCE) > lines.WORTH_A_LINE > lines.score(less, SINCE)


def test_every_passage_stays_and_warnings_are_only_folded():
    sued = "On June 3, 2026, a class action was filed against us over faulty batteries sold in Europe."
    out = arranged(passage(WARNING), passage(sued))
    assert [(p["lines"], p["place"]) for p in out] == [([sued], "first"), ([WARNING], "general")]


def test_a_list_of_new_lawsuits_is_not_folded_as_a_warning():
    item = passage("we shared how our customers drive with others without asking them first;")
    for name, place in (("Legal proceedings", "first"), ("Risk factors", "general")):
        section = {"name": name, "added": [dict(item)]}
        lines.arrange([section], SINCE)
        assert section["added"][0]["place"] == place


def test_each_fact_of_a_passage_has_its_own_line_in_the_order_of_the_report():
    sold = "In May 2026, we completed the sale of our paper business for $1.2 billion in cash."
    cut = "In June 2026, we announced a restructuring that will close our plant in Ohio."
    filler = "Our teams in every region did good work, and we thank all of them for it."
    suit = "On June 9, 2026, a former supplier filed a lawsuit against us in Delaware over unpaid invoices."
    (out,) = arranged(passage(cut, filler, suit, sold))
    assert out["lines"] == [cut, suit, sold]


def test_a_passage_is_a_repeat_only_if_all_its_lines_were_shown():
    sold = "In May 2026, we completed the sale of our paper business for $1.2 billion in cash."
    same = "We completed the sale of our paper business for $1.2 billion in cash in May 2026."
    other = same.replace("$1.2 billion", "$900 million")
    suit = "On June 9, 2026, a former supplier filed a lawsuit against us in Delaware over unpaid invoices."
    first = {"name": "Management's discussion", "added": [passage(sold)]}
    second = {"name": "Legal proceedings", "added": [passage(same), passage(suit, same), passage(other)]}
    lines.arrange([first, second], SINCE)
    places = {tuple(p["lines"]): p["place"] for p in second["added"]}
    assert places == {(same,): "repeat", (suit, same): "first", (other,): "first"}


def test_a_new_title_is_not_said_twice():
    title = "Our Chief Executive Officer resigned in June 2026, and we may not find a good successor soon."
    body = "Our Chief Executive Officer resigned on June 12, 2026, and Maria Lopez was appointed in the interim."
    (out,) = arranged(passage(body, title=title, new_title=True))
    assert title not in out["lines"] and out["lines"]
    (alone,) = arranged(passage("It is so.", title=title, new_title=True))
    assert title not in alone["lines"]


def test_how_it_ended_stands_beside_what_happened():
    resigned = "On June 2, 2026, our Chief Executive Officer, Charles Moore, resigned after a review by the Board."
    middle = "The Board thanked everyone who had taken part in the work."
    back = "On June 20, 2026, the Board reinstated Charles Moore in every role that he had held."
    (out,) = arranged(passage(resigned, middle, back))
    assert back in [*out["lines"], out["later"]]


def test_a_long_sentence_is_cut_after_the_words_that_make_it_news():
    start = " ".join(["word"] * 36)
    s = f"{start} our Chief Executive Officer resigned from every one of the many roles that he held at the group."
    cut = lines.shorten(s)
    assert cut.endswith("...") and "resign" in cut and len(cut) < len(s)
    assert lines.shorten("\u2022 We sold the plant.") == "We sold the plant."
    almost = " ".join(["word"] * (lines.CUT + lines.A_FEW))
    assert lines.shorten(almost) == almost


def test_a_policy_that_says_it_changed_is_never_folded():
    out = arranged(passage(WARNING) | {"otherwise": True}, passage(WARNING) | {"otherwise": False})
    assert [p["place"] for p in out] == ["first", "repeat"]


def test_a_comparison_with_the_year_before_is_not_old_news():
    rose = "Net revenue of $1.0 billion increased 8.1% from $938.2 million in the third quarter of 2025."
    past = "Net revenue of $1.0 billion was reached with great effort in the third quarter of 2025."
    assert lines.score(rose, SINCE) > lines.GENERAL > lines.score(past, SINCE)


def test_what_a_word_means_is_not_news():
    s = "“Penalties” means fines, penalties or other sanctions that were imposed by governmental authorities."
    assert lines.score(s, SINCE) < lines.GENERAL


def test_a_report_filed_in_december_already_covered_its_year():
    s = "Net sales in 2025 declined because we had cancelled two programs for older products."
    assert lines.score(s, date(2025, 12, 1)) < lines.score(s, date(2025, 11, 1))


def test_a_dated_event_stays_news_when_the_sentence_also_says_what_may_follow():
    since = date(2026, 8, 5)
    fell = (
        "For example, in October 2026, the trading prices of our Class A common stock and of certain of our "
        "outstanding notes declined significantly, which may make it harder for us to borrow."
    )
    taxed = (
        "In September 2026, Illinois enacted a tax on certain digital asset transactions, and other states may follow."
    )
    only_a_risk = "Our lenders may declare a default, and the prices of our notes could decline significantly."
    assert lines.score(fell, since) > lines.score(only_a_risk, since) + 3
    assert lines.score(taxed, since) > lines.score(only_a_risk, since) + 3


def test_a_point_in_a_list_needs_no_full_stop_when_it_gives_a_figure():
    since = date(2026, 8, 5)
    assert lines.score("• Net revenue of $1.0 billion, increased 8.1% from $938.2 million", since) > -9
    assert lines.score("◦ Net interest margin increased 4 basis points to 3.57% from 3.53%", since) > -9
    assert lines.score("• we violated the Telephone Consumer Protection Act; and", since) == -9
    assert lines.score("Net revenue of $1.0 billion, increased 8.1% from $938.2 million", since) == -9
