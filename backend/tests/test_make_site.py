import ast
import importlib
import json

import pytest

from app import config


def test_everything_the_website_script_takes_from_the_app_still_exists():
    """It only runs before a release, so a part that moved would be noticed very late."""
    tree = ast.parse((config.ROOT / "backend" / "make_site.py").read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "app" for a in n.names}
    used = {
        (n.value.id, n.attr)
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in names
    }
    assert len(names) > 5 and len(used) > 8
    assert [f"{m}.{a}" for m, a in sorted(used) if not hasattr(importlib.import_module(f"app.{m}"), a)] == []


def test_every_company_of_the_website_has_all_its_files():
    """The website's build reads each of them, and stops if one is missing."""
    import make_site

    if not (make_site.OUT / "companies.json").exists():
        pytest.skip("the website's data is not here")
    listed = list(make_site.company_list()["symbol"])
    assert len(listed) == len(set(listed)) and set(listed) >= make_site.NASDAQ
    assert [c["symbol"] for c in json.loads((make_site.OUT / "companies.json").read_text(encoding="utf-8"))] == listed
    for part in ("company", "changes", "insiders", "signs"):
        assert sorted(p.stem for p in (make_site.OUT / part).glob("*.json")) == sorted(listed), part
