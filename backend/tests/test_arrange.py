"""The order of a company's page: only what someone changed is kept."""

import re

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import ROOT

client = TestClient(main.app)
USUAL = {"sections": [], "away": []}


def test_the_page_is_the_usual_one_until_someone_changes_it():
    assert client.get("/api/page-order").json() == USUAL
    mine = {"sections": ["debt", "price", "outlook"], "away": ["outlook"]}
    assert client.put("/api/page-order", json=mine).status_code == 204
    assert client.get("/api/page-order").json() == mine
    assert client.put("/api/page-order", json=USUAL).status_code == 204
    assert client.get("/api/page-order").json() == USUAL


@pytest.mark.parametrize(
    ("sections", "away"),
    [
        (["debt", "debt"], []),
        (["debt"], ["price"]),
        (["<b>debt</b>"], []),
        (["https://example.org"], []),
        ([f"section{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(41)], []),
        ("debt", []),
    ],
)
def test_nothing_but_names_of_sections_is_kept(sections, away):
    assert client.put("/api/page-order", json={"sections": sections, "away": away}).status_code == 422
    assert client.get("/api/page-order").json() == USUAL


def test_every_section_that_can_be_moved_is_on_the_page():
    source = ROOT / "frontend" / "src"
    listed = re.search(r"SECTIONS = \{(.*?)\}", (source / "lib" / "arrange.ts").read_text(), re.S)[1]
    sections = dict(re.findall(r'(\w+): "([^"]+)"', listed))
    tabs = {n for p in source.rglob("*.tsx") for n in re.findall(r'data-part="([^"]+)"', p.read_text())}
    assert len(sections) == 20 and set(sections.values()) <= tabs
    assert client.put("/api/page-order", json={"sections": list(sections), "away": []}).status_code == 204
