import json
from pathlib import Path

import pytest

from app import changes, market, reading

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


def test_numbers_from_an_older_report_are_not_shown_beside_a_newer_one():
    rows = [year("2025-03-31", debt=100.0), year("2026-03-31", debt=110.0)]
    shown, hidden = ({"now": {"period_end": end}} for end in ("2026-03-28", "2026-09-30"))
    changes._add_numbers(shown, rows)
    changes._add_numbers(hidden, rows)
    assert shown["numbers"]["lines"][0]["line"] == "debt"
    assert hidden["numbers"] is None


def test_serious_events_come_before_longer_general_wording():
    general = " ".join(
        f"Our plans for {a} may take longer than expected and may not appeal to every buyer."
        for a in ("new colours", "larger stores", "a loyalty scheme", "a second brand")
    )
    lawsuit = "On March 3, 2026, a class action was filed against us over faulty batteries sold in Europe."
    out = section(f"{OLD}\n\n{general}\n\n{lawsuit}")
    first = out["added"][0]
    assert new_text([first]) == lawsuit
    assert (first["topics"], first["specific"]) == (["Legal"], True)


def test_tables_are_left_to_the_numbers_section():
    table = "Net sales by region 2026 2025 Change Americas $ 178,353 $ 167,045 7 % Europe 111,032 101,328 10 %"
    assert changes.is_table(table)
    assert not changes.is_table(
        "Costs rose by $303 million, or 7%, and $396 million, or 3%, because we hired more people."
    )
    assert section(f"{OLD}\n\n{table}")["added"] == []


class Note:
    def __init__(self, number, title, text):
        self.number, self.title, self.text = number, title, text


class Filing:
    form, accession_no, cik, company, filing_date = "10-K", "1", 1, "Co", "2026-02-01"

    def __init__(self, section, notes):
        self.section, self.notes = section, notes

    def obj(self):
        return self

    def __getitem__(self, key):
        return self.section


@pytest.fixture
def reports(monkeypatch):
    """Reports that are at hand. The helper cannot start, so MMI does its work."""
    monkeypatch.setattr(reading, "page_of", lambda filing: "")
    monkeypatch.setattr(reading, "_notes", lambda filing: filing.notes)
    monkeypatch.setattr(reading.sys, "executable", "/no/such/program")


POINTER = "See Note 14, Contingencies, in the financial statements."


def test_a_legal_section_that_points_to_a_note_is_read_from_the_note(reports):
    # As at Microsoft, the note's position in the data is not the number the report gives it.
    notes = [
        Note(14, "Leases", "Leases " * 200),
        Note(16, "Commitments and contingencies", "NOTE 13 - GUARANTEES " * 40),
        Note(17, "CONTINGENCIES", "NOTE 14 - CONTINGENCIES " * 40),
    ]
    old = Filing("Item 3. We settled one small case last year.", [Note(9, "Legal matters", "Older note " * 40)])
    (now, before), from_note = reading.read([Filing(POINTER, notes), old])
    assert from_note
    assert now[reading.LEGAL].startswith("NOTE 14") and before[reading.LEGAL].startswith("Older note")
    assert now[reading.RISKS] == POINTER  # the other sections stay as they were


def test_an_ambiguous_note_is_not_guessed(reports):
    notes = [Note(3, "Legal costs", "a " * 400), Note(4, "Contingencies", "b " * 400)]
    (now,), from_note = reading.read([Filing(POINTER, notes)])
    assert (now[reading.LEGAL], from_note) == (POINTER, False)


def test_the_helper_sends_back_what_it_read(monkeypatch):
    # Stands in for the helper, so that nothing is downloaded.
    def helper(command, **_):
        paper, job, *rest = command[3:]
        asked = json.loads(Path(paper).read_text())
        assert (asked["cik"], asked["accession_no"], asked["form"]) == ("1", "1", "10-K")
        Path(paper).write_text(json.dumps({name: "Résumé “text”" for name in reading.SECTIONS["10-K"].values()}))

    monkeypatch.setattr(reading.subprocess, "run", helper)
    (now,), from_note = reading.read([Filing("", [])])
    assert (now[reading.RISKS], from_note) == ("Résumé “text”", False)


class Found(list):
    def head(self, n):
        return self[:n]


class Lists:
    """A company with so many filings that they are in several lists, the newest first."""

    def __init__(self, *lists):
        self.data, self.lists, self.broken = self, lists, False
        self._files, self._loaded_all_filings, self.read = list(range(len(lists))), False, []

    def _load_older_filings(self):
        if self.broken:
            raise ConnectionError
        self.read += self._files

    def get_filings(self, trigger_full_load=True, **_):
        if trigger_full_load:
            self.read += self._files
        found = [f for i in self.read for f in self.lists[i]]
        return Found(found)


def test_older_lists_are_read_only_as_far_back_as_needed():
    company = Lists([], ["2026"], ["2025"], ["2024"], ["2023"])
    assert changes._latest(company, "10-K") == ["2026", "2025"]
    assert (company.read, company._files) == ([0, 1, 2], [3, 4])
    young = Lists(["2026"], [])
    assert changes._latest(young, "10-K") == ["2026"]


def test_an_older_list_that_could_not_be_read_is_not_forgotten():
    company = Lists(["2026"], ["2025"])
    company.broken = True
    with pytest.raises(ConnectionError):
        changes._latest(company, "10-K")
    company.broken = False
    assert changes._latest(company, "10-K") == ["2026", "2025"]


def test_equally_close_sentences_give_the_same_answer_every_time():
    words = "alpha bravo cedar delta ember frost grove haven".split()
    text = "\n\n".join(f"The {' '.join(words[i:] + words[:i])} plan number {chr(97 + i)} is ready." for i in range(8))
    base = changes.Baseline([text])
    assert {base.closest("The alpha bravo cedar delta ember frost grove haven plan is almost ready.")[1]} == {
        "The alpha bravo cedar delta ember frost grove haven plan number a is ready."
    }


def test_a_fund_is_told_it_has_no_reports_and_missing_figures_do_not_hide_the_text(monkeypatch):
    import edgar

    def no_figures(symbol):
        raise market.DataUnavailable("No financial statements found.")

    report = {"form": "10-K", "period_end": "2025-12-31"}
    monkeypatch.setattr(changes, "sec_identity", lambda: "A Name a@b.co")
    monkeypatch.setattr(edgar, "set_identity", lambda _: None)
    monkeypatch.setattr(edgar, "Company", lambda symbol: symbol)
    monkeypatch.setattr(changes, "financials", no_figures)
    monkeypatch.setattr(changes, "_compare", lambda *_: {"now": report})
    monkeypatch.setattr(
        changes, "_latest", lambda company, form: ["new", "old"] if (company, form) == ("CO", "10-K") else []
    )
    changes.changes.clear()
    with pytest.raises(market.DataUnavailable, match="no two US annual reports"):
        changes.changes("FUND")
    assert changes.changes("CO")["reports"] == [{"now": report, "numbers": None}]
    changes.changes.clear()
