"""Moved figures and loans: two different things must never be compared, and nothing may be explained by guessing."""

from datetime import date

import pytest

from app import changes, figures, loans
from app.reading import DEBT, RESULTS

LAST = date(2024, 12, 31)


def found(before: list[str], now: list[str]) -> list[tuple[str, str]]:
    pairs = [(b, n) for b in before for n in now if b != n]
    return [(f["before"], f["now"]) for f in figures.find(pairs, now, before, LAST)]


@pytest.mark.parametrize(
    ("before", "now", "what"),
    [
        (
            "The Company had availability of approximately $6.3 billion as of December 31, 2024.",
            "The Company had availability of approximately $4.4 billion as of December 31, 2025.",
            ("$6.3 billion", "$4.4 billion"),
        ),
        ("The margin is 1.75% per annum.", "The margin is 1.50% per annum.", ("1.75%", "1.50%")),
        ("We have 133,000 team members.", "We have 104,000 team members.", ("133,000", "104,000")),
        # The coupon is a part of the name, and the balance is not.
        ("We owe $9 million of 5.40% notes.", "We owe $4 million of 5.40% notes.", ("$9 million", "$4 million")),
        # Last year's figure stands in both, so only the first one is new.
        (
            "The liability was $256 million as of February 1, 2025 and $100 million as of February 3, 2024.",
            "The liability was $386 million as of January 31, 2026 and $256 million as of February 1, 2025.",
            ("$256 million", "$386 million"),
        ),
        (
            "The maturity date was extended to October 10, 2025.",
            "The maturity date was extended to October 9, 2026.",
            ("October 2025", "October 2026"),
        ),
    ],
)
def test_a_figure_or_a_due_date_that_moved_is_found(before, now, what):
    assert found([before], [now]) == [what]


@pytest.mark.parametrize(
    ("before", "now"),
    [
        ("We had $100 million of cash.", "We had $105 million of cash."),  # hardly moved
        ("As of December 31, 2024, see Note 9.", "As of December 31, 2025, see Note 14."),
        ("Our 7.000% Senior Notes are guaranteed.", "Our 4.500% Senior Notes are guaranteed."),
        ("We owe $300 million on the 2029 Notes.", "We owe $900 million on the 2034 Notes."),  # another loan
        ("In March 2024, we issued $600 million of debt.", "In August 2026, we issued $1.5 billion of debt."),
        (
            "Interest was $5 million and $9 million, respectively.",
            "Interest was $9 million and $2 million, respectively.",
        ),
        (
            "Subsequent to June 30, 2026, we funded $18 million.",
            "Subsequent to September 30, 2026, we funded $123 million.",
        ),
        ("We had $20 million of letters of credit.", "We had $80 million of letters of credit."),
    ],
)
def test_other_loans_events_and_names_are_not_moves(before, now):
    assert found([before], [now]) == []


def test_the_mark_of_a_footnote_is_left_out():
    now, before = "(b)We may borrow $4.4 billion.", "(b)We may borrow $6.3 billion."
    [move] = figures.find([(before, now)], [now], [before], LAST)
    assert (move["sentence"], move["sentence_before"]) == (now[3:], before[3:])


def test_two_loans_in_the_same_words_are_not_mixed_up():
    # Tyson has a facility of $2.5 billion, as before, and a new one of $750 million.
    before = ["At September 27, 2025, amounts available under this facility totaled $2.5 billion."]
    new_loan = "At October 3, 2026, amounts available under this facility totaled $750 million."
    same_loan = "At October 3, 2026, amounts available under this facility totaled $2.5 billion."
    assert found(before, [new_loan, same_loan]) == []


def test_what_stood_a_year_earlier_is_neither_new_nor_the_figure_before():
    before = ["As of December 31, 2023, we owed $113 million.", "As of December 31, 2024, we owed $67 million."]
    now = ["As of December 31, 2024, we owed $67 million.", "As of December 31, 2025, we owed $28 million."]
    assert found(before, now) == [("$67 million", "$28 million")]


def test_one_amount_in_several_sentences_is_shown_once():
    before = ["The $2.5 billion facility has covenants.", "Lenders may raise the $2.5 billion facility."]
    now = ["The $3.5 billion facility has covenants.", "Lenders may raise the $3.5 billion facility."]
    assert found(before, now) == [("$2.5 billion", "$3.5 billion")]


def test_a_section_shows_moved_figures_apart_from_rewording():
    before = "The Company had availability of approximately $6.3 billion under its facilities as of December 31, 2024."
    now = before.replace("6.3", "4.4").replace("2024", "2025")
    out = changes.compare_section(DEBT, now, before, [], annual=True, last=LAST)
    assert [f["now"] for f in out["figures"]] == ["$4.4 billion"] and out["reworded"] == out["added"] == []
    assert [text for text, changed in out["figures"][0]["pieces"] if changed] == ["$4.4", "2025."]
    long = " ".join([before] * 20), " ".join([now] * 20)
    assert changes.compare_section(RESULTS, long[1], long[0], [], annual=True, last=LAST)["figures"] == []


@pytest.mark.parametrize(
    ("sentence", "due"),
    [
        ("We redeemed $700 million of 7.50% senior notes due 2027.", [(2027, None)]),
        ("The maturity date was extended to October 9, 2026.", [(2026, 10)]),
        ("We repaid a term loan facility due May 2028.", [(2028, 5)]),
        ("We renewed our facilities, extending the maturity dates to July 2027.", [(2027, 7)]),
        ("We extended the maturity dates of two facilities, respectively, to July 2027.", [(2027, 7)]),
        ("The Company fully redeemed its 2026 Notes.", [(2026, None)]),
        ("The 2025-1 Notes repaid notes with an Anticipated Repayment Date of May 2026.", [(2026, 5)]),
        ("We entered into the 2024 Term Loan.", []),  # named after the year it began
    ],
)
def test_when_a_loan_is_due_is_read_from_its_sentence(sentence, due):
    assert loans.due_dates(sentence) == due


REDEEMED = "In June 2025, the Company fully redeemed its 2026 Notes."
ISSUED = "In May 2025, the Company issued $1.25 billion of 8.500% senior notes due 2028."


def test_only_what_was_done_and_fits_the_move_explains_it():
    old = "In June 2023, the Company redeemed $100 million of its 2026 Notes."
    may = "The Company may redeem the 2026 Notes at any time."
    said = loans.done("\n\n".join([REDEEMED, ISSUED, old, may]))
    assert may not in said
    year = {y: date(y, 12, 28) for y in (2026, 2027, 2028)}
    assert loans.explain(said, year[2026], False, LAST) == [REDEEMED]
    assert loans.explain(said, year[2028], True, LAST) == [ISSUED]
    assert loans.explain(said, year[2028], False, LAST) == []  # borrowing more does not explain that less is due
    assert loans.explain(said, year[2027], True, LAST) == []
    assert loans.done(None) is None
    later = "In July 2025, we extended the maturity date of our facility to July 2027."  # Enbridge
    assert loans.explain([later], year[2027], True, LAST) == [later]
    assert loans.explain([later], year[2027], False, LAST) == []


def test_a_loan_is_placed_in_the_companys_own_year():
    june, january = date(2027, 6, 28), date(2027, 1, 28)
    assert loans._falls_in((2026, 11), june) and not loans._falls_in((2027, 11), june)
    assert not loans._falls_in((2026, None), june)  # nobody can tell which half
    assert loans._falls_in((2026, None), january) and not loans._falls_in((2027, None), january)


def test_a_list_of_two_years_moves_every_year_and_is_left_out():
    was = "2024 \u2013 $40 billion, US$33 billion; 2023 \u2013 $38 billion, US$31 billion."
    now = "2025 \u2013 $43 billion, US$45 billion; 2024 \u2013 $40 billion, US$33 billion."
    assert figures.moved(was, now) is None
