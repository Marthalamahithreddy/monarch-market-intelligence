import pytest

from app import changes

RISK = "Our suppliers may raise prices or stop making the parts that we need for our products."
OUTAGE = "A long outage at our main data center could interrupt sales and harm our reputation with customers."
FILLER = [
    f"We depend on {a} in {b}, and a loss of {a} there would reduce our revenue and our margins for several quarters."
    for a in ("skilled workers", "cargo ships", "retail partners", "patent licences")
    for b in ("Brazil", "Norway", "Kenya", "Vietnam")
]
OLD = "Item 1A. Risk Factors\n\n" + "\n\n".join([RISK, OUTAGE, *FILLER])


def section(now: str, before: str = OLD, annual: bool = True, extra: list | None = None) -> dict:
    return changes.compare_section("Risk factors", now, before, extra or [], annual)


def new_text(passages: list[dict]) -> str:
    return " ".join(text for p in passages for text, new in p["pieces"] if new)


def test_identical_text_has_no_changes():
    out = section(OLD)
    assert (out["added"], out["removed"], out["reworded"], out["unchanged_pct"]) == ([], [], [], 100)


def test_new_and_removed_sentences_are_found_and_nothing_else():
    lawsuit = "Regulators in three states have opened an investigation into how we store customer payment records."
    out = section(OLD.replace(OUTAGE, lawsuit))
    assert new_text(out["added"]) == lawsuit
    assert new_text(out["removed"]) == OUTAGE


def test_only_the_new_part_of_a_paragraph_is_marked():
    extra = "In March a fire destroyed our largest warehouse and most of the finished goods stored inside it."
    out = section(OLD.replace(RISK, f"{RISK} {extra}"))
    assert out["added"][0]["pieces"] == [[RISK, False], [extra, True]]


def test_a_possible_event_that_happened_is_shown_as_reworded():
    out = section(OLD.replace("could interrupt sales and harm", "interrupted sales and harmed"))
    assert out["added"] == []
    assert out["reworded"][0]["before"] == OUTAGE
    assert [text for text, changed in out["reworded"][0]["pieces"] if changed] == ["interrupted", "harmed"]


def test_changed_years_and_amounts_alone_are_not_rewrites():
    old = OLD + "\n\nWe paid $4.1 million in 2024 to settle claims about faulty batteries sold in Europe."
    out = section(old.replace("$4.1 million in 2024", "$5.3 million in 2025"), old)
    assert (out["added"], out["reworded"]) == ([], [])


def test_a_page_break_inside_a_sentence_is_repaired():
    broken = OLD.replace("cargo ships in Kenya, and", "cargo ships in Kenya,\n\n17\n\nTable of Contents\n\nand")
    out = section(broken)
    assert (out["added"], out["removed"], out["reworded"]) == ([], [], [])


def test_a_new_topic_is_told_apart_from_a_longer_old_one():
    title = "We may be unable to buy enough electricity for our computing centers."
    body = "Demand for power has grown quickly near our sites, and local utilities have delayed new connections."
    out = section(f"{OLD}\n\n{title}\n\n{body}")
    assert out["added"][0]["heading"] == title
    assert out["added"][0]["new_heading"]


def test_a_quarterly_update_is_not_reported_as_removing_everything_else():
    out = section("\n\n".join(FILLER * 2), before=OLD, annual=False)
    assert out["removed"] == []


def test_wording_already_in_the_annual_report_is_not_new_in_the_quarter():
    out = section(OLD, before="We have no update to our risk factors.", annual=False, extra=[OLD])
    assert out["added"] == []


@pytest.mark.parametrize(
    ("now", "before", "status"),
    [
        (None, OLD, "missing"),
        ("There were no changes to our risk factors.", OLD, "short"),
        (OLD, "See page 40.", "unreliable"),
        (OLD * 5, OLD, "unreliable"),
    ],
)
def test_a_section_that_cannot_be_compared_says_so(now, before, status):
    out = section(now, before)
    assert out["status"] == status
    assert not out["added"] and not out["removed"]


def test_sentences_are_not_cut_at_abbreviations():
    text = "We sell to the U.S. Navy and to Acme Inc. Both pay late. See “Item 1A. Risk Factors.” It lists more."
    assert changes.sentences(text) == [
        "We sell to the U.S. Navy and to Acme Inc. Both pay late.",
        "See “Item 1A. Risk Factors.”",
        "It lists more.",
    ]


def year(end: str, **lines) -> dict:
    return {"period_end": end, "sources": {}, **{line: None for line, _, _ in changes.NUMBERS}, **lines}


def test_number_changes_mark_only_large_moves():
    out = changes.number_changes(
        [
            year("2024-12-31", gross_margin=40.0, debt=100.0, free_cash_flow=-5.0, shares=100.0),
            year("2025-12-31", gross_margin=37.5, debt=110.0, free_cash_flow=8.0, shares=96.0),
        ]
    )
    found = {x["line"]: (x["change"] and round(x["change"], 2), x["notable"]) for x in out["lines"]}
    assert found == {
        "gross_margin": (-2.5, True),
        "debt": (10.0, False),
        "free_cash_flow": (None, True),  # from burning cash to making it: notable, but no percentage
        "shares": (-4.0, True),
    }


def test_numbers_are_not_compared_across_a_missing_year():
    assert changes.number_changes([year("2023-12-31"), year("2025-12-31")]) is None
