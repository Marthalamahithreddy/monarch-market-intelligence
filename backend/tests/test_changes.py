import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import changes, footnotes, lines, market, reading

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
    lines.arrange([out], date(2025, 11, 1))
    first, second = out["added"]
    assert (new_text([first]), first["lines"], first["place"]) == (lawsuit, [lawsuit], "first")
    assert second["place"] == "general"
    gone = section(OLD, f"{OLD}\n\n{general}\n\n{lawsuit}")["removed"][0]
    assert (new_text([gone]), gone["topics"], gone["specific"]) == (lawsuit, ["Legal"], True)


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
    monkeypatch.setattr(reading, "with_accounts", lambda filing: ("", ""))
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


def test_a_note_with_a_letter_is_found_too(reports):
    legal = [Note(17, "Commitments & Contingencies", "COMMITMENTS & CONTINGENCIES " * 40)]
    (now,), from_note = reading.read([Filing("Refer to note Q, Contingencies, on pages 91 to 93.", legal)])  # IBM
    assert from_note and now[reading.LEGAL].startswith("COMMITMENTS")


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


def test_reports_of_another_company_under_the_same_number_are_not_compared(monkeypatch):
    import edgar

    filed = lambda day: SimpleNamespace(filing_date=day)  # noqa: E731
    lists = {
        "10-K": [filed("2026-03-19"), filed("2025-05-14")],
        "10-Q": [filed("2026-10-30"), filed("2026-07-31")],
    }
    monkeypatch.setattr(changes, "sec_identity", lambda: "A Name a@b.co")
    monkeypatch.setattr(edgar, "set_identity", lambda _: None)
    monkeypatch.setattr(edgar, "Company", lambda symbol: symbol)
    monkeypatch.setattr(changes, "_latest", lambda company, form: lists[form])
    monkeypatch.setattr(
        changes,
        "_compare",
        lambda company, form, now, before, extra: {
            "now": {"form": form, "period_end": "2026-09-30"},
            "read": [f.filing_date for f in (now, before, *extra) if f],
        },
    )
    figures = {"annual": [], "quarters": [], "own_since": "2026-03-19"}
    monkeypatch.setattr(changes, "financials", lambda symbol: figures)
    changes.changes.clear()
    found = changes.changes("NEW")
    assert found["own_since"] == "2026-03-19"
    assert [r["read"] for r in found["reports"]] == [["2026-10-30", "2026-07-31", "2026-03-19"]]
    figures["own_since"] = None
    changes.changes.clear()
    assert len(changes.changes("NEW")["reports"]) == 2
    changes.changes.clear()


def page(*notes: str) -> str:
    return f"<html><body><div>Cover</div>{''.join(notes)}</body></html>"


def note(name: str, text: str, more: str = "") -> str:
    return f'<ix:nonNumeric contextRef="c1" name="{name}" id="n1"{more} escape="true">{text}</ix:nonNumeric>'


MAIN = "us-gaap:DebtDisclosureTextBlock"
LOAN = "In May 2025, we borrowed $2 billion from a group of banks to pay for the purchase of a rival."
BONDS = "Our bonds rank equally with all of our other unsecured debt and have no covenants on profits."


def debt_in(text: str) -> str | None:
    return footnotes.read(text)["debt"]


def test_a_debt_footnote_is_put_together_from_all_its_parts():
    # A page ends inside the footnote. The page number and the heading of the next page are marked as not part of it.
    text = page(
        note(MAIN, f"<div>Debt</div><div>{LOAN}</div>", ' continuedAt="p2"'),
        "<div>41</div>",
        '<ix:continuation id="p3"><p>The last part.</p></ix:continuation>',
        '<ix:continuation id="p2" continuedAt="p3"><ix:exclude><div>Table of Contents</div></ix:exclude>'
        f"<div>Our bonds rank <span>equally</span> with all of our\nother{BONDS.partition('other')[2]}</div>"
        "</ix:continuation>",
        "<div>Leases</div>",
    )
    assert debt_in(text) == f"Debt\n\n{LOAN}\n\n{BONDS}\n\nThe last part."


def test_tables_of_figures_are_left_out_and_bullets_stay():
    cells = "".join(f"<td>{c}</td>" for c in ("Bonds due 2030", "$", "500", "$", "400", "Bonds due 2040", "300", "200"))
    figures = f"<p>______</p><p>Our debt was:</p><table><tr>{cells}</tr></table>"  # the line above goes with them
    bullets = f"<p>Loans:</p><table><tr><td>•</td><td>{LOAN}</td></tr></table>"
    text = page(note(MAIN, f"{figures}{bullets}<p>{BONDS}</p>"))
    assert debt_in(text) == f"Loans:\n\n• {LOAN}\n\n{BONDS}"


@pytest.mark.parametrize(
    ("name", "counts"),
    [
        ("us-gaap:DebtDisclosureTextBlock", True),
        ("us-gaap:LongTermDebtTextBlock", True),
        ("us-gaap:ShortTermDebtTextBlock", True),
        ("us-gaap:FederalHomeLoanBankAdvancesDisclosureTextBlock", True),
        ("us-gaap:SubordinatedBorrowingsDisclosureTextBlock", True),
        ("abc:RevolvingCreditFacilityTextBlock", True),
        ("us-gaap:ScheduleOfDebtTableTextBlock", False),
        ("us-gaap:DebtPolicyTextBlock", False),
        ("us-gaap:DebtInstrumentFaceAmount", False),
        ("us-gaap:InvestmentsInDebtAndMarketableEquitySecuritiesAndCertainTradingAssetsDisclosureTextBlock", False),
        ("us-gaap:LoansNotesTradeAndOtherReceivablesDisclosureTextBlock", False),
        ("us-gaap:IncomeTaxDisclosureTextBlock", False),
        ("debt:IncomeTaxDisclosureTextBlock", False),
    ],
)
def test_only_footnotes_about_the_companys_own_debt_count(name, counts):
    assert footnotes.about_debt(name) == counts


def test_several_debt_footnotes_are_one_text_without_repeats():
    # A bank has one for each kind of debt. In a group, two companies can print the same one.
    text = page(
        note("us-gaap:ShortTermDebtTextBlock", f"<p>{LOAN}</p>"),
        note("us-gaap:IncomeTaxDisclosureTextBlock", "<p>We paid tax.</p>"),
        note("us-gaap:LongTermDebtTextBlock", f"<p>{LOAN}</p><p>{BONDS}</p>"),
    )
    assert debt_in(text) == f"{LOAN}\n\n{BONDS}"
    assert debt_in(page("<p>We have no debt.</p>")) is None


@pytest.mark.parametrize(
    "said, number",
    [
        ("are discussed in Note 12A.", "12"),  # Pfizer
        ("see note 10 to the unaudited statements", "10"),  # UPS
        ("Refer to note Q, Contingencies", "Q"),  # IBM
        ("see Notes 8 and 9", "8"),
        ("NOTES TO THE STATEMENTS", None),
    ],
)
def test_the_number_of_the_note_a_section_points_to(said, number):
    found = reading.POINTS_TO.search(said)
    assert (found and found[1]) == number


def test_an_empty_footnote_does_not_hide_the_others():
    # Citigroup marks a place without any text, and all of its footnotes were missing.
    assert footnotes._paragraphs(" \n\n ") == []
    assert footnotes._paragraphs("One loan.\n\nAnother.") == ["One loan.", "Another."]


def test_a_footnote_that_points_to_itself_ends():
    part = f'<ix:continuation id="p2" continuedAt="p2"><p>{BONDS}</p></ix:continuation>'
    assert debt_in(page(note(MAIN, f"<p>{LOAN}</p>", ' continuedAt="p2"'), part)) == f"{LOAN}\n\n{BONDS}"


def test_a_debt_footnote_that_cannot_be_read_does_not_hide_the_rest(reports, monkeypatch):
    def broken(page):
        raise ValueError

    monkeypatch.setattr(footnotes, "read", broken)
    (now,), _ = reading.read([Filing("Risks", [])])
    assert (now[reading.RISKS], now[reading.DEBT], now[reading.LIVES]) == ("Risks", None, {})


def debt(now, before, annual=True, extra=None) -> dict:
    return changes.compare_section(reading.DEBT, now, before, extra or [], annual)


def test_short_debt_footnotes_are_compared_too():
    out = debt(f"{BONDS}\n\n{LOAN}", BONDS)
    assert (out["status"], new_text(out["added"]), out["removed"]) == ("compared", LOAN, [])
    shrunk = debt(BONDS, "\n\n".join([BONDS, LOAN, *FILLER]))
    assert shrunk["status"] == "compared"
    assert LOAN in new_text(shrunk["removed"])
    assert "Debt and cash" not in shrunk["removed"][0]["topics"]  # above every passage, it would say nothing


def test_a_debt_footnote_that_came_or_went_is_said_and_not_called_a_failure():
    assert debt(None, BONDS)["status"] == "gone"
    assert debt(None, None)["status"] == "missing"
    first = debt(" ".join([LOAN, *FILLER * 2]), None)
    assert first["status"] == "first"
    assert first["text"].startswith(LOAN) and first["text"].endswith("quarters.") and len(first["text"]) <= 1500
    # A quarterly report may leave the footnote out. That does not mean that the debt is gone.
    assert debt(None, BONDS, annual=False)["status"] == "missing"


def test_a_footnote_that_grew_a_lot_is_pointed_out():
    long = "\n\n".join(FILLER * 2)
    assert debt("\n\n".join([long, *FILLER]), long)["grown_pct"] == 50
    assert debt("\n\n".join([long, *FILLER[:4]]), long)["grown_pct"] is None
    assert debt(f"{BONDS} {LOAN}", BONDS)["grown_pct"] is None  # twice as long, but only by a sentence
    assert debt("\n\n".join([long, *FILLER]), long, annual=False)["grown_pct"] is None
    assert section("\n\n".join([long, *FILLER]), long)["grown_pct"] is None  # only for the legal and debt ones


def test_policies_are_read_one_by_one_and_new_rules_for_everyone_are_left_out():
    text = page(
        note("us-gaap:RevenueRecognitionPolicyTextBlock", "<p>We count a sale when the goods arrive.</p>"),
        note("us-gaap:SignificantAccountingPoliciesTextBlock", "<p>All of our policies in one footnote.</p>"),
        note("us-gaap:NewAccountingPronouncementsPolicyPolicyTextBlock", "<p>A new rule for every company.</p>"),
        note("us-gaap:RevenueRecognitionTableTextBlock", "<p>Sales by country.</p>"),
    )
    assert footnotes.read(text)["policies"] == "We count a sale when the goods arrive."
    whole = page(note("us-gaap:SignificantAccountingPoliciesTextBlock", "<p>All of our policies in one footnote.</p>"))
    assert footnotes.read(whole)["policies"] == "All of our policies in one footnote."


@pytest.mark.parametrize(
    ("text", "form", "found"),
    [
        ("5", "ixt-sec:duryear", 5), ("5.5", "ixt-sec:duryear", 5.5), ("P2Y", "", 2), ("P1Y6M", "", 1.5),
        ("seven years", "ixt-sec:durwordsen", 7), ("five\u2011year", "ixt-sec:durwordsen", 5),
        ("thirty-five years", "ixt-sec:durwordsen", 35), ("50 years", "ixt-sec:durwordsen", 50),
        ("18", "ixt-sec:durmonth", 1.5), ("eighteen months", "ixt-sec:durwordsen", 1.5),
        ("the lease term", "", None), ("", "", None),
    ],
)  # fmt: skip
def test_years_are_read_however_they_are_written(text, form, found):
    assert footnotes.years(text, form) == found


def life(member: str, text: str, end: str = "", name: str = "us-gaap:PropertyPlantAndEquipmentUsefulLife") -> str:
    key = f"{member}{end}{text}".replace(" ", "")
    ends = f'<xbrldi:explicitMember dimension="r">us-gaap:{end}imumMember</xbrldi:explicitMember>' if end else ""
    kind = f'<xbrldi:explicitMember dimension="k">{member}</xbrldi:explicitMember>' if member else ""
    return (
        f'<xbrli:context id="{key}"><xbrli:segment>{kind}{ends}</xbrli:segment></xbrli:context>'
        f'<ix:nonNumeric contextRef="{key}" name="{name}" format="ixt-sec:duryear">{text}</ix:nonNumeric>'
    )


def test_useful_lives_are_compared_by_kind():
    policy = note("us-gaap:RevenueRecognitionPolicyTextBlock", "<p>We count sales.</p>")

    def lives(*facts):
        return footnotes.read(page(policy, *facts))["lives"]

    before = lives(
        life("co:ServersAndNetworkEquipmentMember", "6"),
        life("us-gaap:BuildingMember", "20", "Min"),
        life("us-gaap:BuildingMember", "40", "Max"),
        life("us-gaap:VehiclesMember", "8"),
        life("", "3"),  # of what, it does not say
        life("us-gaap:PatentsMember", "9", name="us-gaap:FiniteLivedIntangibleAssetUsefulLife"),
    )
    assert before == {"servers and network equipment": [6, 6], "building": [20, 40], "vehicles": [8, 8]}
    now = lives(
        life("co:ServersAndNetworkEquipmentMember", "5"),
        life("us-gaap:BuildingMember", "20", "Min"),
        life("us-gaap:BuildingMember", "40", "Max"),
        life("us-gaap:FurnitureAndFixturesMember", "7"),
    )
    assert changes.lives_changed(now, before) == [
        {"kind": "servers and network equipment", "now": [5, 5], "before": [6, 6]}
    ]


def test_a_policy_that_says_something_changed_comes_first():
    polished = "Our loyalty points in Peru are worth what a careful buyer would pay. We look at sales in every shop."
    changed = "We changed our estimate of the useful lives of our servers from six to five years. It cost us money."
    rule = "We changed our accounting policies when we adopted ASU 2023-09 in the past year. It had no effect on taxes."
    out = changes.compare_section(reading.POLICIES, "\n\n".join([OLD, polished, rule, changed]), OLD, [], True)
    lines.arrange([out], date(2025, 11, 1))
    assert [p["otherwise"] for p in out["added"]].count(True) == 1
    assert polished in new_text(out["added"][1:]) and rule in new_text(out["added"][1:])
    assert new_text(out["added"][:1]) == changed


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ("Certain amounts in prior years were reclassified to match.", True),
        ("We have recast certain prior period amounts on our statements.", True),
        ("Amounts have been revised to conform to the current year presentation.", True),
        ("The Company has elected the fair value option for these loans.", False),
        ("Changes in fair value are recorded in other income.", False),
        ("We recognize revenue when control passes to the customer.", False),
    ],
)
def test_which_words_say_that_something_changed(text, says):
    assert changes._says_otherwise({"pieces": [[text, True]]}) == says


def test_a_quarter_without_its_own_policies_does_not_mention_them(monkeypatch, tmp_path):
    def reports(filings):
        text = {reading.RISKS: OLD, reading.POLICIES: None, reading.LIVES: {"servers": [5, 5]}}
        return [dict(text) for _ in filings], False

    monkeypatch.setattr(changes, "SAVED", tmp_path)
    monkeypatch.setattr(changes, "read", reports)
    monkeypatch.setattr(changes, "_report", lambda *_: {"period_end": None})
    company, filing, older = Filing("", []), Filing("", []), Filing("", [])
    older.accession_no = "0"
    quarter = [s["name"] for s in changes._compare(company, "10-Q", filing, None, [filing])["sections"]]
    year = changes._compare(company, "10-K", filing, older, [])["sections"]
    assert reading.POLICIES not in quarter and reading.DEBT in quarter
    assert [s["lives"] for s in year if s["name"] == reading.POLICIES] == [[]]


def test_a_figure_that_moved_in_two_sections_is_told_once():
    def section(name, *moved):
        return {"name": name, "figures": [{"what": "figure", "before": b, "now": n} for b, n in moved]}

    risks = section("Risk factors", ("$184 million", "$151 million"), ("51%", "32%"))
    debt = section(changes.DEBT, ("$184 million", "$151 million"))
    changes._once([risks, debt])
    assert [f["now"] for f in risks["figures"]] == ["32%"] and len(debt["figures"]) == 1
