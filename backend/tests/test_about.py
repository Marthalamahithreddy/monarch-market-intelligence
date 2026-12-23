from app import about

APPLE = (
    "Apple Inc. designs and markets smartphones. The company offers iPhone, a line of smartphones; Mac, a line of "
    "personal computers; and wearables, including Apple Watch. In addition, the company operates App Store. It "
    "sells its products through its retail stores; and third-party resellers. It serves consumer and education "
    "markets. The company operates in North and South America, and India. The company was formerly known as Apple "
    "Computer, Inc. and changed its name to Apple Inc. in January 2007. Apple Inc. was founded in 1976 and is "
    "headquartered in Cupertino, California."
)


def topics(text, name=""):
    return {t["label"]: t["items"] for t in about.sort(text, name)["topics"]}


def test_a_description_is_sorted_into_a_summary_facts_and_topics():
    out = about.sort(APPLE, "Apple Inc.")
    assert out["lead"] == "Apple Inc. designs and markets smartphones."
    assert (out["began"], out["year"], out["base"]) == ("founded", 1976, "Cupertino, California")
    assert (out["former"], out["renamed"]) == ("Apple Computer, Inc.", "January 2007")
    assert topics(APPLE) == {
        about.OFFERS: [
            "iPhone, a line of smartphones",
            "Mac, a line of personal computers",
            "Wearables, including Apple Watch",
            "Operates App Store",
        ],
        about.SALES: [
            "Sells its products through its retail stores; and third-party resellers",
            "Serves consumer and education markets",
        ],
        about.PLACES: ["Operates in North and South America, and India"],
    }


def test_shortened_words_do_not_end_a_sentence():
    text = (
        "Meta Platforms, Inc. works with Broadcom Inc. and OpenAI, L.L.C. "
        "The company sells in the U.S. Virgin Islands. It rests."
    )
    assert about.sentences(text) == [
        "Meta Platforms, Inc. works with Broadcom Inc. and OpenAI, L.L.C.",
        "The company sells in the U.S. Virgin Islands.",
        "It rests.",
    ]
    assert len(about.sentences("Renamed to Okta, Inc. Okta, Inc. was founded in 2009.", "Okta, Inc.")) == 2


def test_each_division_gets_its_own_heading_and_full_name():
    out = topics(
        "X makes apps. It operates through two segments, Family of Apps (FoA) and Reality Labs. The FoA segment "
        "offers Facebook; and Threads. This segment also sells ads. The Reality Labs designs glasses."
    )
    assert out == {
        about.PARTS: ["Operates through two segments, Family of Apps (FoA) and Reality Labs"],
        "Family of Apps": ["Facebook", "Threads", "Sells ads"],
        "Reality Labs": ["Designs glasses"],
    }


def test_a_list_stays_whole_when_its_parts_need_the_words_before_them():
    assert topics("X digs. The company is involved in bauxite mining; and alumina refining.") == {
        about.OFFERS: ["The company is involved in bauxite mining; and alumina refining"]
    }


def test_a_last_word_such_as_inc_keeps_its_full_stop():
    assert topics("X sells. It has a partnership with Yahoo, Inc.") == {
        about.PARTNERS: ["It has a partnership with Yahoo, Inc."]
    }


def test_an_unusual_sentence_is_kept_and_missing_facts_stay_empty():
    out = about.sort("X owns land. As of 2026, the firm have 500 forests.")
    assert out["topics"] == [{"label": about.OFFERS, "items": ["As of 2026, the firm have 500 forests"]}]
    assert (out["year"], out["base"], out["former"]) == (None, None, None)


def test_a_former_name_without_a_date():
    text = "D sells power. The company was formerly known as Saasure, Inc. Okta, Inc. was incorporated in 2009."
    out = about.sort(text, "Okta, Inc.")
    assert (out["former"], out["renamed"], out["began"], out["year"]) == ("Saasure, Inc.", None, "incorporated", 2009)


def test_funds_are_not_sorted_and_an_empty_description_is_none():
    out = about.sort("The fund holds shares. It is non-diversified.", "Fund", fund=True)
    assert out["topics"] == [{"label": None, "items": ["It is non-diversified."]}]
    assert about.sort(None) is None and about.sort(" ") is None
