"""What each part of a business earns: a figure that does not add up is worse than none."""

import pytest

from app import breakdown, profits

PART, WITHIN = "StatementBusinessSegmentsAxis", "ConsolidationItemsAxis"
OWN = {WITHIN: "us-gaap:OperatingSegmentsMember"}
CHIPS, APPS = {PART: "co:ChipsMember"}, {PART: "co:AppsMember"}
SALES = [
    ("Total", "Revenues", {}, 100, 80, 70),
    ("Chips", "Revenues", CHIPS, 60, 50, 45),
    ("Apps", "Revenues", APPS, 40, 30, 25),
]


def page(*tables):
    """Each table has lines of a label, an official name, what it is about, and the amounts of three years."""
    contexts, body, n = [], [], 0
    for lines in tables:
        rows = ""
        for label, concept, about, *amounts in lines:
            cells = ""
            for year, amount in zip((2025, 2024, 2023), amounts, strict=False):
                members = "".join(
                    f'<xbrldi:explicitMember dimension="us-gaap:{a}">{m}</xbrldi:explicitMember>'
                    for a, m in about.items()
                )
                contexts.append(
                    f'<xbrli:context id="c{n}"><xbrli:entity><xbrli:segment>{members}</xbrli:segment></xbrli:entity>'
                    f"<xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate><xbrli:endDate>{year}-12-31"
                    "</xbrli:endDate></xbrli:period></xbrli:context>"
                )
                sign = ' sign="-"' if amount < 0 else ""
                cells += (
                    f'<td><ix:nonFraction contextRef="c{n}" name="co:{concept}" scale="6"{sign}>{abs(amount)}'
                    "</ix:nonFraction></td>"
                )
                n += 1
            rows += f"<tr><td>{label}</td>{cells}</tr>"
        body.append(f"<table>{rows}</table>")
    end = '<ix:nonNumeric contextRef="c0" name="dei:DocumentPeriodEndDate">the end</ix:nonNumeric>'
    return f"<html><body><div>{''.join(contexts)}{end}</div>{''.join(body)}</body></html>"


def read(*tables):
    return breakdown.from_page(page(SALES, *tables), {"2025-12-31": 100e6})["profits"]


def earned(found, when="now"):
    return [(r["name"], r[when] and round(r[when] / 1e6)) for r in found["rows"]]


def lines(chips, apps, concept="OperatingIncomeLoss", label="Operating income", **about):
    return [(label, concept, CHIPS | about, *chips), (label, concept, APPS | about, *apps)]


def test_the_parts_add_up_to_what_the_company_gives_for_all_of_them():
    found = read([*lines((30, 20, 15), (-5, -6, -7)), ("Operating income", "OperatingIncomeLoss", {}, 25, 14, 8)])
    assert earned(found) == [("Chips", 30), ("Apps", -5)] and earned(found, "earlier") == [("Chips", 15), ("Apps", -7)]
    assert (found["called"], found["kind"], found["checked"], found["whole"]) == (
        "Operating income",
        "operating",
        True,
        None,
    )
    assert [r["sales"]["now"] for r in found["rows"]] == [60e6, 40e6]


def test_costs_that_belong_to_no_part_are_told():
    head = ("Corporate", "OperatingIncomeLoss", {WITHIN: "us-gaap:CorporateNonSegmentMember"}, -9, -8, -7)
    found = read([*lines((30, 20, 15), (10, 9, 8)), head, ("Total", "OperatingIncomeLoss", {}, 31, 21, 16)])
    assert (found["together"], found["whole"]) == (40e6, 31e6)


def test_parts_that_do_not_add_up_are_not_shown():
    assert read([*lines((30, 20, 15), (10, 9, 8)), ("Total", "OperatingIncomeLoss", {}, 99, 29, 23)]) is None


def test_a_part_without_a_figure_means_that_none_is_shown():
    assert read(lines((30, 20, 15), (10, 9, 8))[:1]) is None


def test_without_a_total_it_says_that_nothing_confirms_it():
    found = read(lines((30, 20, 15), (10, 9, 8), "EarningsBeforeInterestTaxesDepreciationAmortization", "EBITDA (1)"))
    assert (found["called"], found["checked"]) == ("EBITDA", False)


def test_of_two_figures_for_a_part_the_one_that_adds_up_is_taken():
    other = [("Before a write-down", "OperatingIncomeLoss", CHIPS, 44, 43, 42)]
    total = ("Total", "OperatingIncomeLoss", {}, 40, 29, 23)
    assert earned(read(other, [*lines((30, 20, 15), (10, 9, 8)), total])) == [("Chips", 30), ("Apps", 10)]
    assert read(other, lines((30, 20, 15), (10, 9, 8))) is None  # nothing says which one is right


def test_operating_income_goes_before_gross_profit():
    gross = lines((50, 40, 30), (20, 10, 9), "GrossProfit", "Gross profit")
    assert read(gross, lines((30, 20, 15), (10, 9, 8)))["kind"] == "operating"
    assert read(gross)["kind"] == "gross"


def test_what_a_part_sells_to_the_others_counts_beside_its_profit():
    # Chips sells 60 to customers and 20 to Apps, and the table with its profit gives 80.
    both = ("Sales", "Revenues", CHIPS | OWN, 80, 65, 55)
    found = read([both, *lines((30, 20, 15), (10, 9, 8), **OWN)])
    assert [r["sales"]["now"] for r in found["rows"]] == [80e6, 40e6]


@pytest.mark.parametrize(
    "concept",
    [
        "IncomeLossFromEquityMethodInvestments",
        "IncomeTaxExpenseBenefit",
        "NonoperatingIncomeExpense",
        "OtherNonoperatingIncomeExpense",
        "EarningsPerShareBasic",
        "ComprehensiveIncomeNetOfTax",
        "NetIncomeLossAttributableToNoncontrollingInterest",
        "InterestIncomeExpenseNet",
        "GrossProfitPercentage",
        "OtherSegmentIncomeExpense",  # Duke's side line, 644 beside the 5,337 that the part earned
        "NoninterestIncomeOtherOperatingIncome",  # Morgan Stanley's "Other"
        "NetIncomeLossAttributableToNonredeemableNoncontrollingInterest",
        "Revenues",
    ],
)
def test_what_is_no_profit_of_a_part(concept):
    assert profits.kind_of(concept) is None


def test_a_head_office_marked_as_a_part_belongs_to_the_total():
    # LyondellBasell gives its parts and -29 for what belongs to none of them, and the total has both.
    office = {PART: "us-gaap:CorporateNonSegmentMember"}
    lines = [
        ("EBITDA", "SegmentEBITDA", CHIPS, 30, 20, 10),
        ("EBITDA", "SegmentEBITDA", APPS, 10, 8, 6),
        ("EBITDA", "SegmentEBITDA", office, -5, -4, -3),
    ]
    found = read([*lines, ("EBITDA", "SegmentEBITDA", {}, 35, 24, 13)])
    assert [r["now"] for r in found["rows"]] == [30e6, 10e6] and found["whole"] == 35e6
    assert read([*lines, ("EBITDA", "SegmentEBITDA", {}, 50, 24, 13)]) is None


def test_a_side_line_and_nothing_but_zeros_are_no_profit():
    # Olin gives other operating income by part, which is zero, and further down what each part earned.
    side = [
        ("Other operating income", "OtherOperatingIncome", p, *a) for p, a in ((CHIPS, (5, 4, 3)), (APPS, (1, 1, 1)))
    ]
    zeros = [("Operating income", "OperatingIncomeLoss", p, 0, 0, 0) for p in (CHIPS, APPS)]
    assert read([*side, *zeros]) is None


@pytest.mark.parametrize(
    ("concept", "label", "called"),
    [
        ("OperatingIncomeLoss", "Chips operating profit", "Operating income"),  # UPS has the name of a part there
        ("OperatingIncomeLoss", "Operating profit", "Operating profit"),
        (
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "Chips",
            "Income before taxes",
        ),
        (
            "IncomeLossFromContinuingOperationsBeforeInterestExpenseAndTaxes",
            "Chips",
            "Income before interest and taxes",
        ),
    ],
)
def test_the_profit_has_a_name_that_can_be_read(concept, label, called):
    given = [(label, concept, CHIPS, 30, 20, 15), (label, concept, APPS, 5, 6, 7), (label, concept, {}, 35, 26, 22)]
    assert read(given)["called"] == called


def test_figures_with_the_wrong_sign_are_shown_as_the_page_has_them():
    # PPL marks its profits as losses and its head office's costs as a gain. The page itself has them right.
    office = ("Corporate net loss", "NetIncomeLoss", {PART: "us-gaap:CorporateMember"}, 5, 4, 3)
    marked = [*lines((-30, -20, -10), (-11, -8, -6), "NetIncomeLoss", "Net income"), office]
    seen = page(SALES, [*marked, ("Net income", "NetIncomeLoss", {}, 36, 24, 13)])
    before, _, costs = seen.partition("<td>Corporate net loss</td>")
    found = breakdown.from_page(
        before + "<td>Corporate net loss</td>" + costs.replace("<td><ix", "<td>(<ix", 3), {"2025-12-31": 100e6}
    )["profits"]
    assert earned(found) == [("Chips", 30), ("Apps", 11)] and found["whole"] == 36e6


def test_a_loss_without_a_minus_stays_a_loss():
    found = read(lines((-30, -20, -10), (-10, -8, -6), label="Operating loss"))
    assert earned(found) == [("Chips", -30), ("Apps", -10)]


LOANS = {PART: "co:LoansMember"}
THIRD = [
    ("Total", "Revenues", {}, 100, 80, 70),
    ("Chips", "RevenueFromContractWithCustomerExcludingAssessedTax", CHIPS, 50, 45, 40),
    ("Apps", "RevenueFromContractWithCustomerExcludingAssessedTax", APPS, 30, 20, 18),
    ("Lending", "RevenueNotFromContractWithCustomer", {}, 20, 15, 12),
]


def test_sales_without_a_contract_belong_to_the_part_that_has_all_of_them():
    # Harley-Davidson's lending: 19% of its sales, and more than all of its profit.
    own = ("Lending", "RevenueNotFromContractWithCustomer", LOANS, 20, 15, 12)
    earns = [*lines((-3, 4, 5), (-7, -10, -9)), ("Operating income", "OperatingIncomeLoss", LOANS, 49, 25, 20)]
    seen = page([*THIRD, own], [*earns, ("Operating income", "OperatingIncomeLoss", {}, 39, 19, 16)])
    found = breakdown.from_page(seen, {"2025-12-31": 100e6})
    assert earned(found["profits"]) == [("Chips", -3), ("Apps", -7), ("Lending", 49)]
    assert found["profits"]["whole"] is None and not any("correction" in r for r in found["splits"]["parts"])


def test_a_large_part_without_a_profit_means_that_an_unconfirmed_one_is_not_shown():
    gross = lines((9, 8, 7), (-4, -5, -6), "GrossProfit", "Gross profit")
    assert breakdown.from_page(page(THIRD, gross), {"2025-12-31": 100e6})["profits"] is None


def test_a_business_marked_as_a_head_office_is_a_part():
    # UPS
    office = {WITHIN: "us-gaap:CorporateNonSegmentMember"}
    sales = [*SALES[:2], ("Apps", "Revenues", APPS, 25, 20, 18), ("SCS", "Revenues", office, 15, 10, 7)]
    earns = [*lines((30, 20, 15), (10, 9, 8)), ("Other profit", "OperatingIncomeLoss", office, 5, 4, 3)]
    seen = page(sales, [*earns, ("Operating profit", "OperatingIncomeLoss", {}, 45, 33, 26)])
    found = breakdown.from_page(seen, {"2025-12-31": 100e6})["profits"]
    assert earned(found) == [("Chips", 30), ("Apps", 10), ("Corporate", 5)]
    assert (found["called"], found["whole"]) == ("Operating income", None)


HEAD = {WITHIN: "us-gaap:CorporateNonSegmentMember", PART: "us-gaap:CorporateAndOtherMember"}


def test_a_head_office_that_is_marked_as_a_part_belongs_to_the_costs():
    # Fortive's gross profit would be shown instead, because its operating profit seemed not to add up.
    own = lines((30, 20, 15), (10, 9, 8), **OWN)
    gross = lines((50, 40, 35), (20, 19, 18), "GrossProfit", "Gross profit", **OWN)
    head = ("Corporate", "OperatingIncomeLoss", HEAD, -9, -8, -7)
    found = read([*own, head, ("Total", "OperatingIncomeLoss", {}, 31, 21, 16)], [*gross])
    assert (found["kind"], found["together"], found["whole"], found["checked"]) == ("operating", 40e6, 31e6, True)


def test_a_head_office_that_is_marked_as_a_gain_by_mistake():
    # AMD: 7,701 for its parts, 4,007 for all the rest, and 3,694 in total.
    rest = ("All other", "OperatingIncomeLoss", {WITHIN: "us-gaap:MaterialReconcilingItemsMember"}, 9, 8, 7)
    found = read([*lines((30, 20, 15), (10, 9, 8), **OWN), rest, ("Total", "OperatingIncomeLoss", {}, 31, 21, 16)])
    assert earned(found) == [("Chips", 30), ("Apps", 10)] and found["whole"] == 31e6


def test_an_adjusted_gross_margin_is_a_gross_profit_and_a_percentage_is_not():
    axon = lines((30, 20, 15), (10, 9, 8), "AdjustedGrossMargins", "Adjusted gross margin")
    found = read(axon)
    assert (found["kind"], found["called"], found["checked"]) == ("gross", "Adjusted gross margin", False)
    in_percent = page(SALES, axon).replace('AdjustedGrossMargins" scale="6"', 'AdjustedGrossMargins" scale="-2"')
    assert breakdown.from_page(in_percent, {"2025-12-31": 100e6})["profits"] is None


ALL_ELSE = {PART: "us-gaap:AllOtherSegmentsMember"}
ONE_LARGE = [("Total", "Revenues", {}, 100, 80), ("Dialysis", "Revenues", {PART: "co:DialysisMember"}, 86, 70)]


def one_large(total, rest=(9, 8), name=ALL_ELSE):
    tables = [
        [*ONE_LARGE, ("Other", "Revenues", name, 14, 10)],
        [
            ("Dialysis", "OperatingIncomeLoss", {PART: "co:DialysisMember"} | OWN, 20, 21),
            ("Other", "OperatingIncomeLoss", name | OWN, *rest),
            *([("Total segment margin", "OperatingIncomeLoss", OWN, *total)] if total else []),
        ],
    ]
    return breakdown.from_page(page(*tables), {"2025-12-31": 100e6})["profits"]


def test_one_large_part_and_the_rest_need_a_total_that_confirms_them():
    assert earned(one_large((29, 29))) == [("Dialysis", 20), ("Other", 9)]  # DaVita
    assert one_large(None) is None and one_large((40, 40)) is None
    assert one_large((20, 21), rest=()) is None
    assert one_large((29, 29), name={PART: "us-gaap:CorporateMember"}) is None  # a head office is no business
