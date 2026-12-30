"""Claims that are gone and own figures that count something else: other words for the same thing are no change."""

import pytest

from app import boasts, changes, measures


def gone(before: str, now: str, elsewhere: str = "") -> list[str]:
    everywhere = boasts.everywhere(f"<p>{now}</p><p>{elsewhere}</p>")
    return [b["before"] for b in boasts.gone([before], [now], everywhere, "Acme Corp")]


LEADER = "BetterHelp, our mental health service, is the leader in the online therapy market by number of members."
PROVIDER = (
    "BetterHelp, our mental health service, is a leading provider in the online therapy market by number of members."
)


def test_a_claim_that_became_weaker_is_gone_and_the_weaker_one_stands_beside_it():
    [claim] = boasts.gone([LEADER], [PROVIDER], [PROVIDER], "Acme Corp")
    assert claim == {"before": LEADER, "now": PROVIDER, "first": True}


def test_a_claim_that_only_moved_or_was_reworded_is_not_gone():
    assert gone(LEADER, "We sell therapy.", elsewhere=LEADER) == []
    assert gone(PROVIDER, "Our online therapy service BetterHelp is a leader in the mental health market.") == []
    assert gone(PROVIDER, LEADER) == []  # it claims more now


def test_a_company_can_call_itself_by_its_name():
    said = "Acme is one of the largest makers of anvils in the world."
    assert gone(said, "Acme makes anvils.") == [said]


@pytest.mark.parametrize(
    "sentence",
    [
        "Prior to joining us, Mr. Smith served as an officer of a leading global provider of software.",
        "She is responsible for our industry-leading supply chain organization.",
        "We strive to be a global leader in water stewardship.",
        "We run a recycling program in partnership with TerraCycle, a leader in product recycling.",
        "This may have an adverse effect on our earnings and competitive advantage.",
        "The US Gulf Coast is well positioned to be a leading export hub.",
        "Our two largest steel plants are Indiana Harbor and Burns Harbor.",
        "We focused our efforts on our most valuable and profitable franchises.",
        "Emissions from shipping are by far the largest source of our emissions.",
        "Our employees grow through leadership training.",
        "Users can open our app across the most popular client devices.",
    ],
)
def test_what_is_no_claim_about_the_company_is_left_out(sentence):
    assert gone(sentence, "We sell many things.") == []


def test_a_business_section_that_was_cut_wrongly_says_nothing():
    old = {changes.BUSINESS: LEADER * 40}
    assert changes.boasts_gone({changes.BUSINESS: "Short."}, old, "Acme") == []
    assert changes.boasts_gone({}, old, "Acme") == []


EBITDA = "Adjusted EBITDA is defined as net income plus interest expense, income taxes, depreciation and amortization"


def test_a_figure_that_names_one_more_thing_has_changed():
    [found] = measures.changed(
        [f"{EBITDA}, goodwill impairment and stock compensation."], [f"{EBITDA} and stock compensation."]
    )
    assert (found["name"], found["added"], found["gone"]) == ("Adjusted EBITDA", ["goodwill impairment"], [])
    [found] = measures.changed([f"{EBITDA}."], [f"{EBITDA} and restructuring charges."])
    assert (found["added"], found["gone"]) == ([], ["restructuring charges"])


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (
            "Core earnings are defined as earnings attributable to Edison shareholders less non-core items.",
            "Core earnings are defined as earnings available to Edison shareholders less non-core items.",
        ),
        (
            f"{EBITDA}.",
            "We define adjusted EBITDA as net income (loss) before interest, taxes, depreciation, and amortization.",
        ),
        (
            f"{EBITDA} and restructuring charges.",
            f"{EBITDA} and restructuring charges, which primarily include severance.".replace(" and rest", " • rest"),
        ),
    ],
)
def test_other_words_for_the_same_things_are_no_change(before, now):
    assert measures.changed([now], [before]) == []


def test_all_explanations_of_one_figure_count_together():
    """Carvana explains one figure twice. One of the two lost a word that the other still has."""
    long, short = f"{EBITDA} and restructuring expense.", f"{EBITDA}."
    assert measures.changed([long, short], [long, long.replace("is defined", "is a measure defined")]) == []


def test_a_list_after_a_colon_belongs_to_the_sentence():
    now = [
        "We define adjusted EBITDA as net income excluding:",
        "•income taxes",
        "•interest expense",
        "•depreciation",
        "•merger costs",
    ]
    before = ["We define adjusted EBITDA as net income excluding income taxes, interest expense and depreciation."]
    [found] = measures.changed([*now, "Revenue grew because of tariffs."], before)
    assert found["added"] == ["merger costs"]


def test_a_sentence_that_shares_little_is_another_figure():
    assert (
        measures.changed(
            ["Adjusted income excludes tariffs, storms, fires and floods."],
            [f"Adjusted income excludes {w}." for w in ("rent", "fuel")],
        )
        == []
    )


def test_the_page_gets_both_versions_with_the_new_words_marked():
    now, before = ({changes.RESULTS: f"{EBITDA}{more}."} for more in (" and merger costs", ""))
    [found] = changes.measures_changed(now, before)
    [pair] = found["pairs"]
    assert pair["before"] == f"{EBITDA}." and any("merger costs" in text for text, new in pair["pieces"] if new)


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (
            "We are the market share leader among pizza companies in the United States.",
            "Acme is the leader in pizza by share of the market in the United States.",
        ),
        ("We believe our leadership position in beauty is strong.", "Our leadership position gives us an advantage."),
        ("We are a leader in the experiences category.", "Acme is a leader in experiences for travelers."),
    ],
)
def test_the_same_claim_in_other_words_is_not_gone(before, now):
    assert gone(before, now) == []


def test_a_claim_made_twice_is_shown_once():
    said = "We are the largest maker of anvils in the world."
    assert len(boasts.gone([said, said], ["We make anvils."], [], "Acme Corp")) == 1


@pytest.mark.parametrize(
    "sentence",
    [
        "Our strategy is to invest in growth and innovation to be a market leader.",
        "The most advanced of our product candidates aims to treat a rare disease.",
        "We deliver insights to customers, leading them to more informed decisions and better business results.",
        "Many of the largest companies in the world rely on our software to secure their private clouds.",
        "In 2024, we executed the asset's largest re-drill program to date of 29 wells at our Alaska site.",
        "We spoke with Olympians, leading psychologists and best-selling authors to support our global teams.",
        "Many of these companies are leading franchises with strong management teams, which we believe will help.",
        "We have funds that invest in the technology sector in leading growth companies across Europe.",
    ],
)
def test_wishes_own_products_and_investments_are_no_claims(sentence):
    assert boasts.said([sentence], "Acme Inc.") == []


def test_the_mark_of_a_footnote_is_no_part_of_a_name():
    found = measures.definitions(["Adjusted operating income(1), which excludes acquisition-related costs, grew 9%."])
    assert [f["name"] for f in found] == ["Adjusted operating income"]


def test_one_thing_under_two_names_is_no_change():
    before = (
        "Non-GAAP income excludes amortization of patents, restructuring costs, tax reform and licensing arrangements."
    )
    assert measures.changed([before.replace("licensing arrangements", "license agreements")], [before]) == []


def test_a_sentence_about_all_figures_and_an_amount_are_no_names():
    assert measures.definitions(["We present certain non-GAAP financial measures that exclude gains and pay."]) == []
    [found] = measures.definitions(
        ["Because non-GAAP adjusted operating expenses exclude strategy costs and Network initiatives of $11 million."]
    )
    assert "Network initiatives" in found["items"].values()
