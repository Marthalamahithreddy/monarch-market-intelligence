import ast
import importlib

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
