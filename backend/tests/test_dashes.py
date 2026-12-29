"""No long dash may show anywhere in the app: not in MMI's own words, and not in words that come from elsewhere."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SIGNS = re.compile(r"[\u2012-\u2015\u2e3a\u2e3b]|\\u201[2-5]|&[mn]dash;|&#821[12];")


def test_the_pages_have_no_long_dash_of_their_own():
    files = [
        p for p in (ROOT / "frontend/src").rglob("*") if p.suffix in (".ts", ".tsx", ".css") and p.name != "plain.ts"
    ]
    files += [
        ROOT / "frontend/index.html",
        *ROOT.glob("*.md"),
        *(ROOT / "docs").glob("*.md"),
        *(ROOT / ".github").glob("**/*.md"),
        *(ROOT / ".github").glob("**/*.yml"),
        *(ROOT / "frontend/site-data").glob("*.html"),
    ]
    assert len(files) > 100
    assert [p.name for p in files if SIGNS.search(p.read_text("utf-8"))] == []


WORDS = {
    "Other income (loss) \u2014 net also included": "Other income (loss), net also included",
    "Risk Factors\u2014COVID-19, \u2014Intellectual Property": "Risk Factors: COVID-19, Intellectual Property",
    "from 2024 \u2013 2026": "from 2024-2026",
    "Payor Group Pressures\u2013\u2013Pricing": "Payor Group Pressures: Pricing",
    "See Note 9 \u2014 Commitments and \u2014The Economy": "See Note 9: Commitments and The Economy",
    "on pages 126\u2013136": "on pages 126-136",
    "a rate of 4\u20134.25%, or 4%\u20144.25%": "a rate of 4-4.25%, or 4%-4.25%",
    "Fell \u20135% (\u2013$3)": "Fell \u22125% (\u2212$3)",
    "asset\u2013holding companies": "asset-holding companies",
    "Int\u2019l. \u2014 \u2014 \u2014 \u2014 Worldwide $2,194": "Int\u2019l. - - - - Worldwide $2,194",
    "\u2014Changing U.S. coverage": "Changing U.S. coverage",
    "see \u201cBusiness\u2014Patents\u2014\u201d": "see \u201cBusiness: Patents\u201d",
    "It fell \u2014 a lot \u2014.": "It fell, a lot.",
    "\u2014" * 15: "",
    "\u2014": "-",
    "\u2022\u2014One": "\u2022 One",
    "one \u2014\ntwo": "one\ntwo",
    "a well-known \u22124% stays": "a well-known \u22124% stays",
}


def run(script: str):
    """Runs the pages' own code. Node reads TypeScript by itself from 22.18 on."""
    node = shutil.which("node")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout if node else ""
    found = re.match(r"v(\d+)\.(\d+)", version)
    if not found or tuple(map(int, found.groups())) < (22, 18):
        pytest.skip("needs Node 22.18 or later")
    lib = (ROOT / "frontend/src/lib/plain.ts").as_uri()
    code = f'import {{ plainText, readPlain }} from "{lib}"; process.stdout.write(JSON.stringify({script}))'
    done = subprocess.run([node, "--input-type=module", "-e", code], capture_output=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_words_from_elsewhere_lose_their_long_dashes():
    assert run(f"{json.dumps(list(WORDS))}.map(plainText)") == list(WORDS.values())


def test_a_dash_between_two_pieces_of_a_passage_becomes_a_comma_or_a_colon():
    pieces = [
        ["Note 8", False],
        ["\u2014 Debt \u2014", True],
        ["and more", False],
        ["\u2014", True],
        ["\n", False],
        ["\u2014 last", False],
    ]
    data = json.dumps({"rows": [{"name": "A \u2014 B", "n": 1, "none": None}], "pieces": pieces})
    out = run(f"readPlain({json.dumps(data)})")
    assert out["rows"] == [{"name": "A: B", "n": 1, "none": None}]
    assert " ".join(t for t, _ in out["pieces"]) == "Note 8: Debt, and more, \n last"


def test_no_saved_filing_shows_a_long_dash():
    files = sorted((ROOT / "frontend/site-data/site/changes").glob("*.json"))
    if not files:
        pytest.skip("the website's data is not here")
    paths = json.dumps([str(p) for p in files])
    out = run(f'{paths}.map((p) => JSON.stringify(readPlain(process.getBuiltinModule("fs").readFileSync(p, "utf8"))))')
    assert len(out) == len(files)
    assert not SIGNS.search("".join(out))
