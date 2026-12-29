"""The guide must cover the whole app. These tests read the web app's source, so that nothing new can be missed."""

import json
import re
from pathlib import Path

import pytest

from app.config import ROOT

SRC = ROOT / "frontend" / "src"
GUIDE = (SRC / "guide" / "content.ts").read_text()
COVERED = {name for part in re.findall(r"covers: \[(.*?)\]", GUIDE, re.S) for name in re.findall(r'"([^"]+)"', part)}
IDS = re.findall(r"^ {8}id: \"([^\"]+)\"", GUIDE, re.M)
FILES = {p.relative_to(SRC).as_posix(): p.read_text() for p in SRC.rglob("*.tsx")}


def test_every_section_with_a_place_in_a_page_menu_is_explained():
    named = {n for text in FILES.values() for n in re.findall(r'data-part="([^"{}$]+)"', text)}
    named |= {n for text in FILES.values() for m in re.findall(r"data-part=\{([^}]*)\}", text)
              for n in re.findall(r'"([^"]+)"', m) if n != "10-K"}  # fmt: skip
    assert len(named) > 15
    assert named - COVERED == set()


def test_every_page_and_view_is_explained():
    pages = set(re.findall(r'full: "([^"]+)"', FILES["components/Sidebar.tsx"])) - {"Guide", "Practice portfolio"}
    views = re.search(r"const VIEWS = \{(.*?)\}", FILES["pages/Portfolio.tsx"])[1]
    assert pages - COVERED == set()
    assert set(re.findall(r"(\w+):", views)) - COVERED == set()


def test_every_help_mark_leads_somewhere():
    asked = {i for text in FILES.values() for i in re.findall(r'<Help id="([^"]+)"', text)}
    assert len(asked) > 15 and asked - set(IDS) == set()


def test_every_link_in_the_guide_opens_a_page_that_exists():
    routes = re.findall(r'<Route path="(/[^"]*)"', FILES["main.tsx"])
    known = [re.compile(re.sub(r":\w+", "[^/]+", r) + "$") for r in routes]
    links = [to.split("?")[0] for to in re.findall(r'to: "([^"]+)"', GUIDE)]
    assert links and all(any(k.match(to) for k in known) for to in links)


def test_every_shortcut_opens_a_page_that_exists_and_no_two_are_the_same():
    text = (SRC / "lib" / "keys.ts").read_text()
    keys, places = zip(*re.findall(r'key: "(.)", to: "([^"]+)"', text), strict=True)
    assert len(keys) == len(set(keys)) == len(set(places)) > 5
    assert set(places) <= set(re.findall(r'<Route path="(/[^"]*)"', FILES["main.tsx"]))


def test_no_two_entries_share_a_name():
    assert len(IDS) == len(set(IDS)) > 40


def test_the_guide_was_checked_for_this_version():
    """Read the guide against the changelog before changing its version."""
    version = json.loads((ROOT / "frontend" / "package.json").read_text())["version"]
    assert re.search(r'GUIDE_VERSION = "([^"]+)"', GUIDE)[1] == version


@pytest.mark.parametrize("field", ["short"])
def test_short_explanations_stay_short(field):
    texts = re.findall(rf'^ {{8}}{field}: "((?:[^"\\]|\\.)*)"', GUIDE, re.M)
    assert len(texts) == len(IDS)
    assert max(map(len, texts)) <= 200


def test_the_lists_of_limits_stay_short():
    """A new feature is not a reason for a new limit. Remove it, or explain it in the Guide beside the feature."""
    readme = (ROOT / "README.md").read_text().split("\n## Limits\n")[1].split("\n## ")[0]
    guide = re.search(r'id: "limits",.*?read: \[(.*?)\]', GUIDE, re.S)[1]
    assert 0 < len(re.findall(r"^- ", readme, re.M)) <= 6
    assert 0 < len(re.findall(r'^ +"', guide, re.M)) <= 6


PAGES = [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]


def linked(page: Path) -> list[tuple[Path, str]]:
    """The files and headings of this project that a page links to."""
    found = re.findall(r"\]\((?!https?:)([^)#]*)#?([^)]*)\)", page.read_text("utf-8"))
    return [((page.parent / file).resolve() if file else page, heading) for file, heading in found]


def test_every_picture_is_there_and_used():
    used = {file for page in PAGES for file, _ in linked(page) if file.suffix == ".png"}
    assert used == set((ROOT / "docs").resolve().glob("*.png"))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_no_link_between_the_pages_is_broken(page):
    for file, heading in linked(page):
        assert file.exists(), file
        if heading:
            titles = re.findall(r"^#+ (.+)$", file.read_text("utf-8"), re.M)
            assert heading in {re.sub(r"[^\w -]", "", t.lower()).replace(" ", "-") for t in titles}, heading
