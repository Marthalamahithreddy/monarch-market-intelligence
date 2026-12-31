"""How a report splits its sales, read from the marks in its page."""

import json
from types import SimpleNamespace

import pytest

from app import breakdown, loans, market, parts, reading

NOW, BEFORE = ("2025-01-01", "2025-12-31"), ("2024-01-01", "2024-12-31")
EARLIER = ("2023-01-01", "2023-12-31")
PART, PRODUCT, REGION = "StatementBusinessSegmentsAxis", "ProductOrServiceAxis", "StatementGeographicalAxis"
WITHIN = "ConsolidationItemsAxis"
TOTAL = ("Total sales", {}, 100, 80)


def page(*lines, concept="Revenues", days=(NOW, BEFORE), words=""):
    """One table. A line is its label, what it is about, and the amounts of both years in millions."""
    contexts, body = [], []
    for i, (label, about, *amounts) in enumerate(lines):
        cells = ""
        for j, (amount, (start, end)) in enumerate(zip(amounts, days, strict=True)):
            members = "".join(
                f'<xbrldi:explicitMember dimension="us-gaap:{a}">{m}</xbrldi:explicitMember>' for a, m in about.items()
            )
            contexts.append(
                f'<xbrli:context id="c{i}_{j}"><xbrli:entity><xbrli:segment>{members}</xbrli:segment></xbrli:entity>'
                f"<xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate>"
                "</xbrli:period></xbrli:context>"
            )
            sign = ' sign="-"' if amount < 0 else ""
            cells += (
                f'<td><ix:nonFraction contextRef="c{i}_{j}" name="us-gaap:{concept}" scale="6"{sign}>{abs(amount)}'
                "</ix:nonFraction></td>"
            )
        body.append(f"<tr><td>{label}</td>{cells}</tr>")
    ends = '<ix:nonNumeric contextRef="c0_0" name="dei:DocumentPeriodEndDate">the end</ix:nonNumeric>'
    return f"<html><body><div>{''.join(contexts)}{ends}</div><p>{words}</p><table>{''.join(body)}</table></body></html>"


def read(*lines, sales=None, **more):
    return breakdown.from_page(page(*lines, **more), sales or {"2025-12-31": 100e6})


def rows(split):
    return [(r["name"], round(r["now"] / 1e6), round(r["before"] / 1e6)) for r in split]


def test_a_group_next_to_what_is_inside_it_is_not_counted_twice():
    out = read(
        TOTAL,
        ("Search", {PRODUCT: "co:SearchMember"}, 50, 40),
        ("Video ads", {PRODUCT: "co:VideoAdsMember"}, 20, 15),
        ("Advertising", {PRODUCT: "co:AdvertisingMember"}, 70, 55),
        ("Cloud", {PRODUCT: "co:CloudMember"}, 30, 25),
    )
    assert (out["until"], out["now"], out["before"]) == ("2025-12-31", 100e6, 80e6)
    assert rows(out["splits"]["products"]) == [("Search", 50, 40), ("Video ads", 20, 15), ("Cloud", 30, 25)]


def test_rows_that_add_up_in_one_year_only_are_not_a_split():
    out = read(TOTAL, ("Chips", {PART: "co:ChipsMember"}, 60, 50), ("Software", {PART: "co:SoftwareMember"}, 40, 20))
    assert out["splits"] == {}


def test_the_year_before_that_is_shown_if_it_adds_up_too():
    three = {"days": (NOW, BEFORE, EARLIER)}
    total = ("Total", {}, 100, 80, 70)
    out = read(
        total, ("Chips", {PART: "co:ChipsMember"}, 60, 50, 45), ("Apps", {PART: "co:AppsMember"}, 40, 30, 25), **three
    )
    assert out["earlier"] == 70e6 and [r["earlier"] for r in out["splits"]["parts"]] == [45e6, 25e6]
    # Parts that were cut differently two years before
    out = read(
        total, ("Chips", {PART: "co:ChipsMember"}, 60, 50, 45), ("Apps", {PART: "co:AppsMember"}, 40, 30, 5), **three
    )
    assert out["splits"]["parts"] and all("earlier" not in r for r in out["splits"]["parts"])


def test_only_a_total_that_agrees_with_the_known_sales_is_used():
    lines = (TOTAL, ("Chips", {PART: "co:ChipsMember"}, 60, 50), ("Software", {PART: "co:SoftwareMember"}, 40, 30))
    assert read(*lines, sales={"2025-12-31": 102e6})["splits"]
    assert not read(*lines, sales={"2025-12-31": 900e6})["splits"]
    assert not read(*lines, sales={"2023-12-31": 100e6})["splits"]


def test_what_the_parts_sell_to_each_other_has_a_row_of_its_own():
    own = {WITHIN: "us-gaap:OperatingSegmentsMember"}
    out = read(
        TOTAL,
        ("Chips", {PART: "co:ChipsMember"} | own, 70, 55),
        ("Software", {PART: "co:SoftwareMember"} | own, 40, 35),
        ("Eliminations", {WITHIN: "us-gaap:IntersegmentEliminationMember"}, -10, -10),
    )
    assert rows(out["splits"]["parts"])[-1] == ("Sales between its own parts", -10, -10)
    assert [r.get("correction", False) for r in out["splits"]["parts"]] == [False, False, True]


def test_what_a_head_office_takes_off_again_is_not_a_part():
    """UnitedHealth marks what its parts sell to each other as sales of its head office, below zero."""
    out = read(
        TOTAL,
        ("Insurance", {PART: "co:InsuranceMember"}, 90, 70),
        ("Clinics", {PART: "co:ClinicsMember"}, 50, 40),
        ("Eliminations", {PART: "us-gaap:CorporateNonSegmentMember"}, -40, -30),
    )
    last = out["splits"]["parts"][-1]
    assert (last["name"], last["correction"]) == ("Corporate and adjustments", True)


def test_parts_that_are_only_given_by_region_are_added_up():
    us, abroad = {REGION: "country:US"}, {REGION: "us-gaap:NonUsMember"}
    out = read(
        TOTAL,
        ("United States", {PART: "co:DrillingMember"} | us, 20, 10),
        ("International", {PART: "co:DrillingMember"} | abroad, 25, 20),
        ("United States", {PART: "co:RefiningMember"} | us, 30, 30),
        ("International", {PART: "co:RefiningMember"} | abroad, 25, 20),
    )
    assert rows(out["splits"]["parts"]) == [("Drilling", 45, 30), ("Refining", 55, 50)]
    assert rows(out["splits"]["regions"]) == [("U.S.", 50, 40), ("Outside the United States", 50, 40)]
    assert out["splits"]["regions"][0]["country"] == "US"


def test_products_inside_one_part_are_completed_with_the_other_parts():
    services = {PART: "co:ServicesMember"}
    out = read(
        TOTAL,
        ("Search", services | {PRODUCT: "co:SearchMember"}, 50, 40),
        ("Ads", services | {PRODUCT: "co:AdsMember"}, 20, 15),
        ("Services", services, 70, 55),
        ("Cloud", {PART: "co:CloudMember"}, 30, 25),
    )
    assert [r[0] for r in rows(out["splits"]["products"])] == ["Search", "Ads", "Cloud"]
    assert [r[0] for r in rows(out["splits"]["parts"])] == ["Services", "Cloud"]


def test_products_of_a_tiny_part_do_not_stand_for_all_products():
    office = {PART: "co:OfficeMember"}
    out = read(
        TOTAL,
        ("Tickets", office | {PRODUCT: "co:TicketsMember"}, 3, 2),
        ("Media", office | {PRODUCT: "co:MediaMember"}, 2, 3),
        ("Office", office, 5, 5),
        ("Fights", {PART: "co:FightsMember"}, 95, 75),
    )
    assert "products" not in out["splits"] and len(out["splits"]["parts"]) == 2


@pytest.mark.parametrize(
    ("label", "member", "words", "name"),
    [
        ("Total Data Center segment", "co:DataCenterSegmentMember", "", "Data Center"),
        ("Gadgets (1)", "co:GadgetsMember", "", "Gadgets"),
        ("2025", "co:MealsAndBeveragesMember", "We sell Meals &amp; Beverages.", "Meals & Beverages"),
        ("2025", "co:CMBUMember", "Our Cloud Memory Business Unit (“CMBU”) grew.", "Cloud Memory Business Unit"),
        ("China (including Hong Kong", "co:ChinaIncludingHongKongMember", "", "China (including Hong Kong)"),
        ("2025", "co:ProductsandServicesOtherMember", "", "Products and Services Other"),
        ("2025", "co:ThousandOaksMember", "", "Thousand Oaks"),
        ("Ticket", "us-gaap:PassengerAirTrafficMember", "", "Ticket"),  # Delta
        ("Corporate &amp; Other", "us-gaap:MaterialReconcilingItemsMember", "", "Corporate & Other"),  # GE
        ("Total adjustments", "us-gaap:MaterialReconcilingItemsMember", "", "Adjustments"),
        ("Consolidated sales and other operating revenues#*", "co:LowerFortyEightSegmentMember", "", "Lower 48"),
        ("Consolidated sales and other operating revenues#*", "co:NorthSlopeMember", "", "North Slope"),
        ("Net Aerospace Technologies sales", "co:AerospaceTechnologiesMember", "", "Aerospace Technologies"),
        ("Net product revenue", "us-gaap:ProductMember", "", "Net product revenue"),
        ("Utility operating revenues", "co:UtilityMember", "", "Utility"),  # Entergy
        ("EMEA 1", "us-gaap:EMEAMember", "", "EMEA"),  # DuPont's footnote
        ("Tower 1", "co:Tower1Member", "", "Tower 1"),
        ("2025", "co:Co_AmericasMember", "", "Americas"),  # Allegion
        (
            "SCS",
            "us-gaap:CorporateNonSegmentMember",
            "Our Supply Chain Solutions (“SCS”) shrank.",
            "Supply Chain Solutions",
        ),  # UPS
        ("SCS", "us-gaap:CorporateNonSegmentMember", "", "Corporate"),
        ("Total Other", "us-gaap:CorporateNonSegmentMember", "", "Other"),  # Cencora
        ("Services", "us-gaap:TechnologyServiceMember", "Technology and service", "Services"),  # IBM
    ],
)
def test_a_part_is_called_what_the_company_calls_it(label, member, words, name):
    out = read(TOTAL, (label, {PART: member}, 60, 50), ("Rest", {PART: "co:RestMember"}, 40, 30), words=words)
    assert out["splits"]["parts"][0]["name"] == name


def test_a_quarterly_report_has_no_yearly_split():
    quarter = (("2025-10-01", "2025-12-31"), ("2024-10-01", "2024-12-31"))
    out = read(TOTAL, ("A", {PART: "co:AaaMember"}, 60, 50), ("B", {PART: "co:BbbMember"}, 40, 30), days=quarter)
    assert out == {"until": None, "now": None, "before": None, "splits": {}, "own_loans": []}


@pytest.fixture
def company(monkeypatch, tmp_path):
    """A company with one annual report, and how often it was read."""
    body = page(TOTAL, ("A", {PART: "co:AaaMember"}, 60, 50), ("B", {PART: "co:BbbMember"}, 40, 30))
    years, reads = [{"period_end": "2025-12-31", "revenue": 100e6}], []

    def apart(job, filing, *rest):
        reads.append(job)
        return breakdown.from_page(body, json.loads(*rest))

    filing = SimpleNamespace(cik=1, accession_no="0000000001-26-000001", form="10-K")
    monkeypatch.setattr(parts, "SAVED", tmp_path)
    monkeypatch.setattr(parts, "sec_identity", lambda: "Test test@example.com")
    monkeypatch.setattr("edgar.set_identity", lambda _: None)
    monkeypatch.setattr("edgar.Company", lambda symbol: symbol)
    monkeypatch.setattr(parts, "_newest", lambda _: filing)
    monkeypatch.setattr(parts, "financials", lambda _: {"annual": years})
    monkeypatch.setattr(reading, "_apart", apart)
    parts.parts.clear()
    yield SimpleNamespace(years=years, reads=reads)
    parts.parts.clear()


def test_a_report_is_read_once_and_then_saved(company):
    first = parts.parts("ACME")["report"]
    parts.parts.clear()
    assert parts.parts("ACME")["report"] == first and company.reads == ["parts"]
    assert first["checked"] and first["url"].startswith("https://www.sec.gov/") and len(first["splits"]["parts"]) == 2


def test_a_report_without_figures_to_check_it_against_is_looked_at_again(company):
    found = company.years.pop()
    assert parts.parts("ACME")["report"]["splits"] == {} and not parts.parts("ACME")["report"]["checked"]
    company.years.append(found)
    parts.parts.clear()
    assert parts.parts("ACME")["report"]["splits"]["parts"]


def test_without_an_annual_report_there_is_nothing_to_show(company, monkeypatch):
    monkeypatch.setattr(parts, "_newest", lambda _: None)
    assert parts.parts("ACME") == {"symbol": "ACME", "report": None}


def test_it_needs_a_contact_for_the_sec(company, monkeypatch):
    monkeypatch.setattr(parts, "sec_identity", lambda: None)
    with pytest.raises(market.DataUnavailable, match="SEC contact"):
        parts.parts("ACME")


def test_a_year_whose_debt_moved_gets_the_reports_own_sentence():
    moved = {"until": "2026-12-28", "amount": 130, "before": 1235, "moved": True}
    stayed = {"until": "2027-12-28", "amount": 500, "before": 500, "moved": False}
    table = {"years": [moved, stayed], "before": {"date": "2024-12-31"}}
    redeemed = "In June 2025, the Company fully redeemed its 2026 Notes."
    assert parts.debt_moves([redeemed], table) == [{"until": "2026-12-28", "said": [redeemed], "limit": False}]
    assert parts.debt_moves(None, table) == [{"until": "2026-12-28", "said": [], "limit": False}]
    assert parts.debt_moves([redeemed], table | {"before": None}) is None


@pytest.mark.parametrize(
    ("sentence", "limit"),
    [
        # Enbridge: the size of the credit lines, and nothing on how much was drawn
        ("In July 2025, we renewed approximately $8.8 billion of our 364-day extendible credit facilities.", True),
        ("We extended our revolving credit facility to 2028, and $300 million was outstanding under it.", False),
        ("We borrowed $500 million under our credit facility due in 2027.", False),
        ("In May 2025, we issued $1.0 billion of notes due 2027.", False),
        ("In May 2025, we entered into a $1.0 billion term loan credit agreement that matures in 2027.", False),
    ],
)
def test_the_size_of_a_credit_line_is_not_what_was_borrowed(sentence, limit):
    assert loans.only_a_limit(sentence) is limit


def side_by_side(*heads):
    """The regions as columns, with their names above them, and one line for each year."""
    regions = {"country:US": (70, 60), "country:CA": (20, 15), "country:GB": (10, 5)}
    lines = [("Revenues", {REGION: code}, *amounts) for code, amounts in regions.items()]
    found = page(TOTAL, *lines)
    first, *others = found.split("<tr><td>Revenues</td>")
    cells = [o.split("</tr>")[0].split("</td>")[:2] for o in others]
    table = "<tr><td></td>" + "".join(f"<td>{h}</td>" for h in heads) + "</tr>"
    for year in (0, 1):
        table += "<tr><td>Revenues</td>" + "".join(c[year] + "</td>" for c in cells) + "</tr>"
    return breakdown.from_page(first + "</table><table>" + table + "</table></body></html>", {"2025-12-31": 100e6})


def test_a_region_that_is_only_a_code_gets_the_name_above_its_column():
    # Broadridge marks what it calls Europe as GB.
    regions = side_by_side("United<br>States", "Canada", "Europe")["splits"]["regions"]
    assert [r["name"] for r in regions][1:] == ["Canada", "Europe"]
    assert [r.get("country") for r in regions][1:] == [None, None]


def test_a_code_without_a_name_above_it_keeps_its_country():
    regions = side_by_side("2025", "2025", "2025")["splits"]["regions"]
    assert [(r["name"], r.get("country")) for r in regions][1:] == [("CA", "CA"), ("GB", "GB")]


def test_a_swap_is_no_loan():
    until, start = breakdown.date(2026, 12, 28), breakdown.date(2024, 12, 31)
    swap = (
        "In May 2025, a subsidiary entered into an interest rate swap agreement with a bank for a notional amount of "
        "$85.9 million, maturing on May 18, 2026."
    )
    loan = "In May 2025, a subsidiary borrowed $85.9 million under a loan, maturing on May 18, 2026."
    assert loans.explain([swap, loan], until, True, start) == [loan]


@pytest.mark.parametrize(
    "beside",
    [
        "The Capped Calls expire on December 1, 2026, and were bought in May 2025 for $10 million with the 2026 Notes.",
        "Interest expense for 2025 included $3.3 million for the notes due December 1, 2026 redeemed in May 2025.",
    ],
)
def test_options_and_the_cost_of_a_loan_do_not_explain_a_debt_year(beside):
    until, start = breakdown.date(2026, 12, 28), breakdown.date(2024, 12, 31)
    done = "In May 2025, we redeemed $500 million of our notes due December 1, 2026."
    assert loans.explain([beside, done], until, False, start) == [done]


def test_products_keep_the_word_sales_and_parts_do_not():
    lines = [("Gas revenues", {PRODUCT: "co:GasMember"}, 60, 50), ("Other", {PRODUCT: "co:RestMember"}, 40, 30)]
    parts = [("Pipes revenues", {PART: "co:PipesMember"}, 60, 45), ("Shops", {PART: "co:ShopsMember"}, 40, 35)]
    out = read(TOTAL, *lines, *parts)["splits"]
    assert out["products"][0]["name"] == "Gas revenues" and out["parts"][0]["name"] == "Pipes"


def test_the_split_without_sales_between_the_parts_goes_first():
    # DaVita gives both: 65 and 47 with 12 taken off again, and 60 and 40.
    between = {WITHIN: "us-gaap:IntersegmentEliminationMember"}
    out = read(
        TOTAL,
        ("Clinics", {PART: "co:ClinicsMember"}, 60, 48),
        ("Labs", {PART: "co:LabsMember"}, 40, 32),
        ("Clinics with the rest", {PART: "co:ClinicsWithOthersMember"}, 65, 52),
        ("Labs with the rest", {PART: "co:LabsWithOthersMember"}, 47, 38),
        ("Between them", {PART: "co:ClinicsMember", **between}, -5, -4),
        ("Between them", {PART: "co:LabsMember", **between}, -7, -6),
    )
    assert rows(out["splits"]["parts"]) == [("Clinics", 60, 48), ("Labs", 40, 32)]


def test_the_words_above_a_column_say_more_than_the_mark():
    row = {"heads": ["Cruise Support", "Cruise Support"]}
    assert breakdown._head_with_more(row, "Cruise") == "Cruise Support"  # Carnival
    for heads, name in ((["Europe Total Sales"], "Europe"), (["Cruise Support", "2025"], "Cruise"), ([], "Cruise")):
        assert breakdown._head_with_more({"heads": heads}, name) is None
