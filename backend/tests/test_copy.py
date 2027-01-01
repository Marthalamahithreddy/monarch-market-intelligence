"""The text behind "Copy what moved": what it holds, what it leaves out, and that every report has its link."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

LIB = (Path(__file__).parents[2] / "frontend/src/lib/moved.ts").as_uri()
SAY = "{amount: (v, c) => `${c} ${v}`, day: (d) => d, year: (d) => `Year to ${d}`, money: (c) => c}"


def copied(changes: dict, financials: dict | None = None, parts: dict | None = None, name: str = "Acme Corp") -> str:
    node = shutil.which("node")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout if node else ""
    found = re.match(r"v(\d+)\.(\d+)", version)
    if not found or tuple(map(int, found.groups())) < (22, 18):
        pytest.skip("needs Node 22.18 or later")
    data = json.dumps({"changes": changes, "financials": financials, "parts": parts})
    code = f'import {{ movedText }} from "{LIB}"; process.stdout.write(movedText({json.dumps(name)}, {data}, {SAY}))'
    done = subprocess.run([node, "--input-type=module", "-e", code], capture_output=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout


def report(**more) -> dict:
    now = {"form": "10-K", "filed": "2026-02-01", "url": "https://sec.gov/new"}
    before = {"form": "10-K", "filed": "2025-02-01", "url": "https://sec.gov/old"}
    return {"now": now, "before": before, "sections": [], **more}


def test_a_quiet_report_still_gives_its_links_and_no_empty_parts():
    text = copied({"symbol": "ACME", "reports": [report()]})
    assert text.startswith("What moved at Acme Corp (ACME)\n\n")
    assert "https://sec.gov/new" in text and "https://sec.gov/old" in text
    for part in ("Debt", "Figures that moved", "Claims that are gone", "count something else"):
        assert part not in text


def test_everything_that_moved_is_in_it_with_the_companys_words():
    figure = {"now": "$4.4 billion", "before": "$6.3 billion", "sentence": "We could borrow $4.4 billion."}
    measure = {
        "name": "Adjusted EBITDA",
        "added": ["impairment of franchises"],
        "gone": [],
        "pairs": [
            {"before": "It leaves out taxes.", "pieces": [["It leaves out taxes", False], ["and impairment.", True]]}
        ],
    }
    boast = {"before": "We are \u201cthe leader\u201d.", "now": "We are a leading provider.", "first": True}
    first = {"place": "first", "heading": "Notes", "new_heading": True, "lines": ["We issued notes."]}
    warns = {"place": "general", "heading": None, "new_heading": False, "lines": ["Rates may rise."]}
    sections = [{"name": "Debt", "added": [first, warns], "figures": [figure]}]
    text = copied({"symbol": "ACME", "reports": [report(sections=sections, measures=[measure], boasts=[boast])]})
    assert "$4.4 billion, before $6.3 billion" in text
    assert "Now also names: impairment of franchises." in text
    assert 'Now: "It leaves out taxes and impairment."' in text
    assert "no longer says: \"We are 'the leader'.\"" in text
    assert "Notes We issued notes." in text and "Rates may rise" not in text


def test_the_debt_by_year_with_what_moved_and_why():
    years = [
        {"until": "2027-12-31", "amount": 90, "before": 50, "moved": True},
        {"until": "2028-12-31", "amount": 40, "before": 40, "moved": False},
    ]
    table = {"date": "2025-12-31", "url": "https://sec.gov/debt", "before": {"date": "2024-12-31"}, "years": years}
    now = {"date": "2026-09-30", "due": 90, "covered": "cash"}
    due = {"currency": "CAD", "lender": False, "now": now, "by_year": {**table, "later": 10, "rest": None}}
    changes = {"symbol": "ACME", "reports": [report()]}
    text = copied(changes, {"debt_due": due})
    assert "CAD 90 was due within a year. Its cash covered that." in text
    assert "- Year to 2027-12-31: CAD 90, before CAD 50" in text
    assert "found no sentence that says why" in text and "https://sec.gov/debt" in text
    assert "Amounts are in CAD." in text
    assert "Ford Credit" not in text
    parts = [{"name": "Cars", "lends": False, "due": 0}, {"name": "Ford Credit", "lends": True, "due": 90}]
    by_part = copied(changes, {"debt_due": {**due, "now": {**now, "covered": None}, "parts": parts}})
    assert "CAD 90 was due within a year.\n- Cars: nothing\n- Ford Credit: CAD 90\n" in by_part
    said = {"report": {"debt": [{"until": "2027-12-31", "said": ["The credit lines were extended."]}]}}
    assert 'The report says: "The credit lines were extended."' in copied(changes, {"debt_due": due}, said)
