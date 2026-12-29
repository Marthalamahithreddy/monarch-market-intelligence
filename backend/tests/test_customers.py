"""The biggest customers' shares of sales, read from the page of a report."""

import pytest

from app import changes, footnotes

YEAR, LAST_YEAR = ("2025-01-01", "2025-12-31"), ("2024-01-01", "2024-12-31")
SALES = "us-gaap:SalesRevenueNetMember"
CUSTOMER = "us-gaap:CustomerConcentrationRiskMember"


def share(
    percent, customer="co:CustomerOneMember", days=YEAR, of=SALES, kind=CUSTOMER, more: dict | None = None, scale=-2
):
    """A marked percentage, as (its context, the number to put in a sentence)."""
    about = {
        "srt:MajorCustomersAxis": customer,
        "us-gaap:ConcentrationRiskByBenchmarkAxis": of,
        "us-gaap:ConcentrationRiskByTypeAxis": kind,
    } | (more or {})
    members = "".join(f'<xbrldi:explicitMember dimension="{k}">{v}</xbrldi:explicitMember>' for k, v in about.items())
    key = f"c{abs(hash((percent, days, *about.items())))}"
    context = (
        f'<xbrli:context id="{key}"><xbrli:entity><xbrli:segment>{members}</xbrli:segment></xbrli:entity><xbrli:period>'
        f"<xbrli:startDate>{days[0]}</xbrli:startDate><xbrli:endDate>{days[1]}</xbrli:endDate></xbrli:period>"
        "</xbrli:context>"
    )
    number = (
        f'<ix:nonFraction contextRef="{key}" name="us-gaap:ConcentrationRiskPercentage1" scale="{scale}">'
        f"{percent}</ix:nonFraction>"
    )
    return context, number


def read(body: str, *shares, days=YEAR, hidden: str = "") -> dict:
    """`body` has a {} for each share."""
    period = (
        f'<xbrli:context id="now"><xbrli:period><xbrli:startDate>{days[0]}</xbrli:startDate>'
        f"<xbrli:endDate>{days[1]}</xbrli:endDate></xbrli:period></xbrli:context>"
    )
    return footnotes.read(
        f'<html><body><div style="display:none"><ix:header><ix:hidden>{hidden}'
        f'<ix:nonNumeric contextRef="now" name="dei:DocumentPeriodEndDate">{days[1]}</ix:nonNumeric>'
        '<ix:nonNumeric contextRef="now" name="dei:EntityRegistrantName">Acme Holdings, Inc.</ix:nonNumeric>'
        f"</ix:hidden><ix:resources>{period}{''.join(s[0] for s in shares)}</ix:resources></ix:header></div>"
        '<ix:nonNumeric contextRef="now" name="us-gaap:SegmentReportingDisclosureTextBlock">'
        f"{body.format(*(s[1] for s in shares))}</ix:nonNumeric></body></html>"
    )["customers"]


def percents(shares: list[dict]) -> list[float]:
    return [s["percent"] for s in shares]


def test_this_year_and_the_year_before_come_from_one_report():
    out = read(
        "<p>We sell chips. In 2025, one customer was {}% of total revenue and another was {}%.</p>"
        "<p>In 2024, one customer was {}% of total revenue.</p>",
        share(14, "co:CustomerTwoMember"),
        share(22),
        share(12, days=LAST_YEAR),
    )
    assert percents(out["now"]) == [22, 14] and percents(out["before"]) == [12] and not out["none"]
    assert out["words"] == [
        "In 2025, one customer was 14% of total revenue and another was 22%.",
        "In 2024, one customer was 12% of total revenue.",
    ]
    assert {s["name"] for s in out["now"]} == {None}  # "Customer One" names nobody


@pytest.mark.parametrize(
    "other",
    [
        {"of": "us-gaap:AccountsReceivableMember"},
        {"kind": "us-gaap:SupplierConcentrationRiskMember"},
        {"kind": "us-gaap:GeographicConcentrationRiskMember"},
        {"more": {"srt:StatementGeographicalAxis": "country:TW"}},
        {"days": ("2023-01-01", "2023-12-31")},
        {"days": ("2025-10-01", "2025-12-31")},
    ],
)
def test_unpaid_bills_suppliers_countries_and_other_times_are_not_a_customers_share(other):
    out = read("<p>One of them was {}% of our total sales.</p>", share(30, **other))
    assert out["now"] == out["before"] == out["words"] == [] and not out["none"]


@pytest.mark.parametrize(("of", "counts"), [("our total revenue", True), ("the revenue of Cloud", False)])
def test_a_share_of_one_segment_is_not_a_share_of_all_sales(of, counts):
    segment = {"us-gaap:StatementBusinessSegmentsAxis": "co:CloudMember"}
    assert bool(read(f"<p>One customer was {{}}% of {of}.</p>", share(30, more=segment))["now"]) == counts


def test_ten_percent_that_nobody_exceeded_is_not_a_customer():
    out = read("<p>No customer exceeded {}% of our sales in 2025.</p>", share("10.0", "co:LargestCustomerMember"))
    assert out["now"] == [] and out["none"]
    assert out["words"] == ["No customer exceeded 10.0% of our sales in 2025."]


def test_a_number_that_the_reader_cannot_see_is_left_out():
    seen = share(40)
    out = read("<p>We sell chips.</p>", seen, hidden=seen[1])
    assert out["now"] == [] and out["words"] == []


@pytest.mark.parametrize(
    ("sentence", "none"),
    [
        ("No single customer accounted for ten percent or more of total revenue.", True),
        ("The Company did not have any customers that accounted for 10% or more of total revenue.", True),
        (
            "No sales to an individual customer or country other than the United States were more than 10% of revenue.",
            True,
        ),
        ("No customer represented more than 10% of Acme’s sales.", True),
        ("No other customer accounted for 10% or more of total revenue.", False),
        ("No customer other than Walmart accounted for 10% or more of total revenue.", False),
        ("No single customer represented more than 10% of Lubrizol’s consolidated revenues.", False),
        ("No customer accounted for more than 10% of the segment’s sales.", False),
        ("No customer accounted for more than 10% of accounts receivable.", False),
        ("One customer paid 10% late.", False),
    ],
)
def test_the_company_says_that_it_has_no_big_customer(sentence, none):
    out = read(f"<p>{sentence}</p>")
    assert out["none"] == none and out["words"] == ([sentence] if none else [])


def test_a_name_is_spelled_as_in_the_report_and_a_group_is_not_one_customer():
    out = read(
        "<p>Sales to McKesson Corporation were {}% of total sales, and to the U.S. government {}%. Our ten largest"
        " customers were {}% of total sales.</p>",
        share(26, "co:McKessonCorpMember"),
        share(11, "co:USGovernmentMember"),
        share(61, "co:TenLargestCustomersMember"),
    )
    assert [(s["percent"], s["name"], s["group"]) for s in out["now"]] == [
        (61, None, True),
        (26, "McKesson", False),
        (11, "U.S. government", False),
    ]


def test_shares_in_a_table_are_read_and_a_line_that_only_introduces_it_is_not_quoted():
    out = read(
        "<p>Customers that were 10% or more of total revenue are presented in the following table:</p>"
        "<table><tr><td><p>Walmart Inc.</p></td><td><p>{}%</p></td><td><p>{}%</p></td></tr></table>",
        share(19, "co:WalmartIncMember"),
        share(17, "co:WalmartIncMember", days=LAST_YEAR),
    )
    assert out["now"] == [{"percent": 19, "name": "Walmart Inc.", "group": False}]
    assert percents(out["before"]) == [17] and out["words"] == []


def test_a_quarterly_report_compares_the_quarter_and_not_the_months_so_far():
    quarter, same_last_year = ("2025-07-01", "2025-09-30"), ("2024-07-01", "2024-09-30")
    months = ("2025-01-01", "2025-09-30")
    out = read(
        "<p>One customer was {}% of total revenue in the quarter and {}% in nine months. It was {}% a year before.</p>",
        share(16, days=quarter),
        share(13, days=months),
        share(23, days=same_last_year),
        days=months,
    )
    assert percents(out["now"]) == [16] and percents(out["before"]) == [23]


def test_a_first_big_customer_beside_the_words_that_there_was_none_before():
    text = (
        "<p>In 2025, one bottler was {{}}% of our revenues."
        " No bottlers or customers were 10% or more of our revenues in {}.</p>"
    )
    assert read(text.format("2024 and 2023"), share(10))["before_none"]
    assert not read(text.format("2023"), share(10))["before_none"]


def test_the_year_before_can_come_from_its_own_report():
    def report(now, before, until, none=False):
        return {"now": now, "before": before, "words": [], "none": none, "before_none": False, "until": until}

    big, small = [{"percent": 22, "name": None, "group": False}], [{"percent": 12, "name": None, "group": False}]
    last = report(small, [], "2024-12-31")
    assert changes.big_customers(report(big, [], "2025-12-31"), last, True)["before"] == small
    assert changes.big_customers(report(big, [], "2027-12-31"), last, True)["before"] == []
    came = changes.big_customers(report(big, [], "2025-12-31"), report([], [], "2024-12-31", none=True), True)
    assert came["before_none"] and came["before"] == []
    # Many quarterly reports leave this to the annual one, so it is not called missing there.
    assert changes.big_customers(report([], [], "2025-09-30"), None, False) is None
    assert changes.big_customers(report([], [], "2025-12-31"), None, True)["now"] == []
    assert changes.big_customers(None, None, True) is None


def test_a_share_that_is_only_written_is_quoted_and_not_turned_into_a_number():
    said = "Sales to our largest customer, Walmart, were 26% and 27% of consolidated net sales in 2025 and 2024."
    out = read(f"<p>We make bleach. {said} One customer was 30% of our segment sales in 2025.</p>")
    assert out["now"] == [] and not out["none"] and out["words"] == [said]
    drugs = (
        "In 2025, our three largest wholesalers each made up between 16 percent and 24 percent of consolidated revenue."
    )
    assert read(f"<p>{drugs}</p>")["words"] == [drugs]  # Eli Lilly
    army = "In 2025, 72% of our total sales were from the U.S. Government."
    others = "In 2025, 17% of our total sales were from non-U.S. government customers."
    assert read(f"<p>{others} {army}</p>")["words"] == [army]
    assert read(f"<p>{said.replace('2025 and 2024', '2023 and 2022')}</p>")["words"] == []


def test_that_nobody_was_large_in_an_older_year_says_nothing_about_this_one():
    assert not read("<p>No customer accounted for 10% or more of total revenue in 2023.</p>")["none"]
    assert read("<p>No customer accounted for 10% or more of total revenue in 2025 and 2024.</p>")["none"]
    assert read("<p>No customer or tenant accounts for 5% or more of our consolidated revenues.</p>")["none"]
    assert not read("<p>No customer accounted for 10% or more of our modules business net sales.</p>")["none"]


def test_a_mark_for_a_product_counts_only_if_the_words_say_all_sales():
    """Monster marks its customers that way, and Gilead only means its product sales."""
    product = {"of": "us-gaap:SalesRevenueProductLineMember"}
    assert percents(read("<p>One bottler was {}% of the Company’s net sales.</p>", share(15, **product))["now"]) == [15]
    assert read("<p>One bottler was {}% of total gross product sales.</p>", share(15, **product))["now"] == []


def test_a_customer_with_two_official_names_counts_once_but_two_customers_can_share_a_number():
    one = "<p>Coca-Cola Consolidated was {}% of our net sales.</p>"
    names = ("co:CocaColaConsolidatedMember", "co:ReyesBottlingMember")
    assert percents(read(one + one, *(share(10, name) for name in names))["now"]) == [10]
    first, second = share(11, "co:AmazonMember"), share(11, "co:WalmartMember")
    nested = (second[0], second[1].replace(">11<", f">{first[1]}<"))
    out = read("<p>Sales to Amazon and to Walmart were each {}% of our net sales.</p>", nested, (first[0], ""))
    assert [(s["percent"], s["name"]) for s in out["now"]] == [(11, "Walmart"), (11, "Amazon")]


def test_every_customer_keeps_a_sentence_and_repeats_are_left_out():
    text = (
        "<p>The largest customer was {}% of our net sales in 2025 and 16% in 2024.</p>"
        "<p>The second largest customer was {}% of our net sales in 2025.</p>"
        "<p>During 2025, our largest customer was {}% of our net sales.</p>"
    )
    big, second = share(17), share(16, "co:CustomerTwoMember")
    assert len(read(text, big, second, (big[0], big[1]))["words"]) == 2


def test_the_company_itself_is_not_the_name_of_a_customer():
    out = read("<p>Apple was {}% of the Company’s net revenue.</p>", share(61, "co:CompanyMember"))
    assert out["now"] == [{"percent": 61, "name": None, "group": False}]


def test_a_single_customer_the_year_before_is_preferred_to_a_few_together():
    def report(before, now=(), until="2025-12-31"):
        return {"now": list(now), "before": before, "words": [], "none": False, "before_none": False, "until": until}

    few, one = {"percent": 27, "name": None, "group": True}, {"percent": 30, "name": "CVS Health", "group": False}
    last = report([], [one, few], "2024-12-31")
    assert changes.big_customers(report([few], [one]), last, True)["before"] == [one, few]
    assert changes.big_customers(report([one], [one]), report([], [few], "2024-12-31"), True)["before"] == [one]


def test_the_sentence_beside_no_other_customer_is_quoted():
    said = "Sales to Walmart Inc. amounted to 34 percent of net sales in 2025."
    out = read(f"<p>{said} These are in our U.S. segments. No other customer exceeded 10 percent of net sales.</p>")
    assert out["words"] == [said] and not out["none"]
    assert read(f"<p>{said}</p>")["words"] == []  # on its own, it could be about anything that is sold


def test_a_table_is_explained_by_a_sentence_from_elsewhere():
    said = "Our largest customers, Target and Walmart, accounted for 18% and 13% of our net sales in 2025."
    table = "<p>Customers with 10% or more of net sales:</p><table><tr><td>A</td><td>{}%</td></tr></table>"
    out = read(f"<p>{said}</p>{table}", share(18, "co:CustomerAMember"))
    assert percents(out["now"]) == [18] and out["words"] == [said]


def test_half_a_sentence_after_a_page_break_is_not_quoted():
    whole = "Sales to these buyers were 29% of our revenue in 2025."
    out = read(
        f"<p>these buyers were {{}}% of our revenue in 2025.</p><p>{whole.replace('29', '{}')}</p>", *[share(29)] * 2
    )
    assert out["words"] == [whole] and percents(out["now"]) == [29]
